import asyncio
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.agentpulse.main import app, local
from backend.agentpulse.ollama import Ollama
from backend.agentpulse.local import ORDER, event
from backend.agentpulse.store import db, ingest, now


class LocalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.dict(os.environ, AGENTPULSE_DB=folder.name+"/test.sqlite", AGENTPULSE_MODEL="qwen3:4b"))
        self.calls = []
        self.fail = self.hold = None
        self.mode = "ok"
        self.enterContext(patch.object(local, "client", Ollama(httpx.MockTransport(self.respond))))

    async def respond(self, request):
        if self.mode == "offline":
            raise httpx.ConnectError("offline")
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models":[] if self.mode == "missing" else [{"name":"qwen3:4b"}]})
        self.assertEqual(request.url.path, "/api/chat")
        body = json.loads(request.content)
        self.calls.append(body)
        n = len(self.calls)
        if self.hold == n:
            await asyncio.sleep(10)
        if self.mode == "timeout":
            raise httpx.ReadTimeout("test")
        if self.fail == n:
            return httpx.Response(200, text='{"done":false}\n')
        text = '{"focus":"token"}' if "focus" in body.get("format",{}).get("properties",{}) else f"output {n}"
        frames = [{"message":{"content":text},"done":False},
                  {"done":True,"prompt_eval_count":30,"eval_count":5,
                   "load_duration":1000000,"eval_duration":500000000}]
        return httpx.Response(200, text="\n".join(map(json.dumps, frames)))

    def launch(self, client):
        response = client.post("/api/local/launch", json={"task":"Plan an app","request_id":"a"})
        self.assertEqual(response.status_code, 202)
        return response.json()["trace_id"]

    def read(self, client, ws, run):
        events = []
        for _ in range(60):
            e = ws.receive_json()
            if e.get("trace_id") == run:
                events.append(e["event_type"])
                if e["event_type"] == "workflow":
                    break
        self.assertIn("workflow", events)
        trace = client.get("/api/traces/"+run+"?environment=local").json()
        self.assertEqual([e["event_type"] for e in trace["events"]], [e for e in events if e!="preview"])
        return trace

    def test_stream_metrics_handoff_isolation_persistence(self):
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            run = self.launch(c)
            trace = self.read(c, ws, run)
            self.assertEqual(trace["workflow"]["status"], "success")
            self.assertEqual([s["agent_id"] for s in trace["spans"]], ORDER)
            self.assertEqual(len(set(b["messages"][0]["content"] for b in self.calls)), 6)
            self.assertFalse(self.calls[0]["think"])
            self.assertEqual(json.loads(self.calls[-1]["messages"][1]["content"])["upstream"]["verification"], "output 5")
            stats = trace["spans"][0]["inference"]
            self.assertEqual((stats["tokens_per_second"], stats["load_duration"]), (10,1000000))
            self.assertGreaterEqual(stats["ttft_ms"], 0)
            dash = c.get("/api/dashboard?environment=local").json()
            self.assertEqual(dash["metrics"]["tokens"], 210)
            self.assertEqual(dash["inference"]["speed"], 10)
            self.assertEqual(c.get("/api/traces/"+run).status_code, 404)
            self.assertEqual(c.get("/api/dashboard?environment=external").json()["metrics"]["total"],0)
            self.assertEqual(self.launch(c), run)
            self.assertEqual(len(self.calls), 6)
            result = c.post("/api/copilot", json=dict(environment="local",trace_id=run,question="tokens?",use_model=True)).json()
            self.assertIn("evidence selection", result["mode"])
        with TestClient(app) as c:
            self.assertEqual(c.get("/api/traces/"+run+"?environment=local").json(), trace)

    def test_nested_retry(self):
        self.fail = 4
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            run = self.launch(c)
            failed = self.read(c, ws, run)
            self.assertEqual(failed["incidents"][0]["category"], "invalid_output")
            self.assertIsNone(failed["spans"][-1]["input_tokens"])
            self.fail = 6
            second = c.post("/api/local/retry/"+run).json()["trace_id"]
            self.read(c, ws, second)
            third = c.post("/api/local/retry/"+second).json()["trace_id"]
            trace = self.read(c, ws, third)
            self.assertEqual(trace["workflow"]["retry_of"], second)
            self.assertEqual(trace["events"][0]["metadata"]["avoided"], 4)
            self.assertEqual(len(trace["spans"]), 2)
            evidence = json.loads(trace["spans"][0]["input"])["upstream"]
            self.assertEqual((evidence["coding"], evidence["research"]), ("output 5","output 2"))
            self.assertTrue(all(i["status"]=="resolved" for i in c.get("/api/incidents?environment=local").json()))
            self.assertEqual(len(self.calls), 8)

    def test_cancel_and_busy(self):
        self.hold = 1
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            self.assertEqual(c.post("/api/local/launch", json={"task":" "}).status_code,422)
            run = self.launch(c)
            self.assertEqual(c.post("/api/local/launch", json={"task":"Other"}).status_code,409)
            self.assertEqual(c.post("/api/local/"+run+"/cancel").status_code,200)
            trace = self.read(c, ws, run)
            self.assertEqual(trace["workflow"]["status"], "cancelled")
            self.assertEqual(trace["incidents"], [])

    def test_injection_and_retry_conflict(self):
        async def delayed(request):
            if request.url.path == "/api/chat":
                await asyncio.sleep(.04)
            return await self.respond(request)
        local.client.transport = httpx.MockTransport(delayed)
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            run = self.launch(c)
            self.assertEqual(c.post("/api/local/"+run+"/inject").status_code,200)
            self.assertEqual(self.read(c, ws, run)["incidents"][0]["category"], "injected")
            retry = c.post("/api/local/retry/"+run).json()["trace_id"]
            self.assertEqual(c.post("/api/local/retry/"+run).status_code,409)
            self.assertEqual(self.read(c, ws, retry)["workflow"]["status"], "success")

    def test_errors_and_fallback(self):
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            for mode, category in [("missing","missing_model"),("offline","offline"),("timeout","timeout")]:
                self.mode = mode
                run = c.post("/api/local/launch", json={"task":"Plan"}).json()["trace_id"]
                trace = self.read(c, ws, run)
                self.assertEqual(trace["incidents"][0]["category"], category)
                result = c.post("/api/copilot", json=dict(environment="local",trace_id=run,question="blocked?",use_model=True)).json()
                self.assertIn("fallback",result["mode"])
                self.assertIn("research",result["answer"])

    def test_restart(self):
        with TestClient(app), db() as conn:
            conn.execute("INSERT INTO workflows VALUES (?,?,?,?,?,?,?,?)",("old","Task","ollama","local",now(),"running",None,None))
            conn.execute("INSERT INTO local_runs VALUES ('old','Task','qwen3:4b',NULL,'{}')")
            ingest(conn,event("old","orchestrator","start"))
        with TestClient(app) as c:
            trace = c.get("/api/traces/old?environment=local").json()
            self.assertEqual(trace["incidents"][0]["category"],"restart")
            self.assertIsNone(trace["spans"][0]["duration_ms"])
            self.assertIsNone(c.get("/api/dashboard?environment=local").json()["p50"])

    def test_origin_protection_and_health(self):
        with TestClient(app) as c:
            self.assertEqual(c.get("/api/local/health").json()["status"], "ready")
            self.assertEqual(c.post("/api/local/launch", json={"task":"Unknown"},
                                    headers={"Origin":"https://example.org"}).status_code, 403)
            self.assertFalse(self.calls)

    def test_split_stream_and_unknown_counts(self):
        class Pieces(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'{"message":{"con'
                yield b'tent":"hello"},"done":false}\n{"done":true}\n'

        async def streaming(request):
            if request.url.path == "/api/chat":
                return httpx.Response(200, stream=Pieces())
            return await self.respond(request)
        local.client.transport = httpx.MockTransport(streaming)
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            run = self.launch(c)
            while True:
                event_message = ws.receive_json()
                if event_message["event_type"] == "preview":
                    self.assertEqual(event_message["text"],"hello")
                    break
                self.assertNotEqual(event_message["event_type"], "workflow")
            while ws.receive_json()["event_type"] != "workflow":
                pass
            trace = c.get("/api/traces/"+run+"?environment=local").json()
            self.assertTrue(all(s["output_tokens"] is None for s in trace["spans"]))
            usage = c.get("/api/analytics?environment=local").json()["inference"]
            self.assertEqual(usage["missing"], 6)
            self.assertIsNone(usage["speed"])
