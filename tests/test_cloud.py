import asyncio
import base64
import importlib
import json
import os
import secrets
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.agentpulse.gemini import Gemini
from backend.agentpulse.ollama import InferenceError
from backend.agentpulse.hosting import HostedAccess


def stream(*frames):
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          text=": heartbeat\r\n\r\n"+"".join("data: "+json.dumps(f)+"\r\n\r\n" for f in frames))


def candidate(text, reason=None):
    return {"candidates": [{"content": {"parts": [{"text":text}]}, "finishReason": reason}]}


def success():
    first = candidate('{"answer":["first",')
    first["candidates"][0]["content"]["parts"].insert(0, {"thought": True, "text": "PRIVATE"})
    first["usageMetadata"] = {"promptTokenCount": 12, "candidatesTokenCount": 2}
    return stream(first, candidate('"second"]}', "STOP"), {
        "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 5,
                          "thoughtsTokenCount": 1, "totalTokenCount": 18}})


class Adapter(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe()
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY=self.key, GEMINI_MODEL="gemini-3.1-flash-lite"))
        self.previews = []

    async def preview(self, text):
        self.previews.append(text)

    async def run_chat(self, handler):
        return await Gemini(httpx.MockTransport(handler)).chat("role", {"task": "plan"}, self.preview)

    async def test_streaming_request_schema_and_usage(self):
        def handler(request):
            self.assertEqual(request.url.host, "generativelanguage.googleapis.com")
            self.assertTrue(request.url.path.endswith("gemini-3.1-flash-lite:streamGenerateContent"))
            self.assertEqual(request.url.params["alt"], "sse")
            self.assertTrue(request.headers["x-goog-api-key"] == self.key)
            self.assertNotIn(self.key, str(request.url))
            config = json.loads(request.content)["generationConfig"]
            self.assertEqual(config["responseJsonSchema"]["required"], ["answer"])
            return success()
        result, stats = await self.run_chat(handler)
        self.assertEqual(result, "first\nsecond")
        self.assertEqual(self.previews, ["first", result])
        self.assertEqual((stats["prompt_eval_count"],stats["eval_count"],stats["total_tokens"]), (12,6,18))
        self.assertGreaterEqual(stats["ttft_ms"], 0)
        self.assertNotIn("tokens_per_second",stats)

    async def test_unknown_usage_and_truncation(self):
        _, stats = await self.run_chat(lambda req: stream(candidate('{"answer":["ok"]}', "STOP")))
        self.assertNotIn("eval_count", stats)
        frame = candidate('{"answer":["partial', "MAX_TOKENS")
        frame["usageMetadata"] = {"candidatesTokenCount": 22}
        with self.assertRaises(InferenceError) as ctx:
            await self.run_chat(lambda req: stream(frame))
        self.assertEqual(ctx.exception.category,"truncated")
        self.assertEqual(ctx.exception.stats["eval_count"],22)
        self.assertEqual(ctx.exception.stats["stop_reason"],"max_tokens")

    async def test_failures_redaction(self):
        for status, category in [(403,"credentials"),(429,"rate_limit"),(503,"provider"),(404,"missing_model")]:
            with self.assertRaises(InferenceError) as ctx:
                await self.run_chat(lambda req: httpx.Response(status,text=self.key))
            self.assertNotIn(self.key,str(ctx.exception))
            self.assertEqual(ctx.exception.category,category)
        for frame, category in [
            ({"error":{"code":429}}, "rate_limit"),
            ({"promptFeedback":{"blockReason":"SAFETY"}},"blocked"),
            (candidate("invalid","STOP"),"invalid_output"),
            (candidate('{"answer":["ok"]}'),"invalid_output"),
            ({"usageMetadata":{"promptTokenCount":-1}},"invalid_output")]:
            with self.assertRaises(InferenceError) as ctx:
                await self.run_chat(lambda req: stream(frame))
            self.assertEqual(ctx.exception.category,category)

    async def test_timeout_cancel_and_no_key(self):
        for error in [httpx.ReadTimeout(self.key), asyncio.CancelledError()]:
            async def handler(req):
                raise error
            if isinstance(error,asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await self.run_chat(handler)
            else:
                with self.assertRaises(InferenceError) as ctx:
                    await self.run_chat(handler)
                self.assertEqual(ctx.exception.category,"timeout")
                self.assertNotIn(self.key,str(ctx.exception))
        with patch.dict(os.environ, GEMINI_API_KEY=""):
            with self.assertRaises(InferenceError):
                await Gemini().check()


class CloudApp(unittest.TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.secret=secrets.token_urlsafe()
        self.host="agentpulse-test.onrender.com"
        self.origin="https://"+self.host
        self.auth={"Authorization":"Basic "+base64.b64encode(("agentpulse:"+self.secret).encode()).decode()}
        self.enterContext(patch.dict(os.environ, RENDER="true",RENDER_EXTERNAL_HOSTNAME=self.host,
            AGENTPULSE_PASSWORD=self.secret,GEMINI_API_KEY=secrets.token_urlsafe(),
            AGENTPULSE_PROVIDER="gemini",AGENTPULSE_DB=folder+"/isolated.sqlite"))
        # Load an independent app without mutating the original local singleton.
        spec=importlib.util.find_spec("backend.agentpulse.main")
        self.module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.requests=[]
        self.module.local.client.transport=httpx.MockTransport(self.respond)
        self.c=self.enterContext(TestClient(self.module.app,base_url=self.origin))

    def respond(self,request):
        body=json.loads(request.content)
        if 'focus' in body["generationConfig"]["responseJsonSchema"]["properties"]:
            return stream(candidate('{"focus":"recovery"}',"STOP"))
        self.requests.append(json.loads(body["contents"][0]["parts"][0]["text"]))
        if len(self.requests)==4:
            return httpx.Response(429,text=os.environ["GEMINI_API_KEY"])
        return success()

    def test_public_simulation_isolated(self):
        public = "/sample/api"
        res = self.c.get(public+"/dashboard?environment=demo")
        self.assertEqual(res.status_code,200)
        self.assertTrue(res.json()["workflows"])
        private = self.c.get("/api/dashboard",headers=self.auth).json()
        self.assertNotEqual(private["workflows"][0]["id"],res.json()["workflows"][0]["id"])
        for path in ["/local/launch","/external/agents","/telemetry"]:
            self.assertIn(self.c.post(public+path,json={}).status_code,(404,405))
        self.assertEqual(self.c.post(public+"/copilot",json={"question":"test","use_model":True}).status_code,403)
        with self.c.websocket_connect("/sample/ws",headers={"host":self.host,"origin":self.origin}) as ws:
            self.assertEqual(ws.receive_json()["event_type"],"connected")
            self.assertTrue(self.c.post(public+"/demo/launch",json={"label":"private text"}).json()["trace_id"])
            self.assertEqual(ws.receive_json()["environment"],"demo")
        self.assertNotIn("private text",self.c.get(public+"/dashboard").text)

    def test_hosted_http_and_socket_guards(self):
        self.assertEqual(self.c.get("/healthz").json(),{"ok":True})
        for path in ["/console","/docs","/openapi.json","/api/health","/api/dashboard","/api/local/health"]:
            self.assertEqual(self.c.get(path).status_code,401)
        self.assertEqual(self.c.post("/api/local/launch",headers=self.auth|{"origin":"https://other.example"}).status_code,403)
        self.assertEqual(self.c.get("/api/runtime",headers=self.auth|{"host":"other.example"}).status_code,403)
        for headers in [{"origin":self.origin}, self.auth, self.auth|{"origin":"https://other.example"}]:
            with self.assertRaises(WebSocketDisconnect), self.c.websocket_connect("/ws",headers=headers|{"host":self.host}):
                self.fail("Unauthenticated or cross-origin socket accepted")
        public=self.c.get("/api/runtime")
        self.assertEqual(public.json(),{"provider":"gemini","hosted":True})
        self.assertNotIn("set-cookie",public.headers)
        self.assertEqual(self.c.post("/api/local/launch",json={}).status_code,401)
        if self.module.dist.is_dir():
            for path in ["/","/index.html",*("/assets/"+p.name for p in (self.module.dist/"assets").glob("index-*"))]:
                page=self.c.get(path)
                self.assertEqual(page.status_code,200)
                self.assertNotIn("set-cookie",page.headers)
            self.assertEqual(self.c.get("/console",headers=self.auth).status_code,200)
        info=self.c.get("/api/runtime",headers=self.auth)
        self.assertEqual(info.json(),{"provider":"gemini","hosted":True})
        self.assertTrue(all(k in info.headers["set-cookie"] for k in ("HttpOnly","Secure","SameSite=Strict")))
        cookie="__Host-ap-ws="+info.cookies["__Host-ap-ws"]
        with self.c.websocket_connect("/ws",headers={"host":self.host,"origin":self.origin,"cookie":cookie}) as ws:
            self.assertEqual(ws.receive_json()["event_type"],"connected")
        with patch.dict(os.environ,AGENTPULSE_PASSWORD=""):
            with self.assertRaises(RuntimeError):
                HostedAccess(self.module.app)
        if self.module.dist.is_dir():
            self.assertIn('id="root"',self.c.get("/",headers=self.auth).text)

    def test_judge_access(self):
        import hashlib
        self.enterContext(patch("backend.agentpulse.hosting.JUDGE_END", 4102444800))
        self.enterContext(patch.object(self.module,"JUDGE_END",4102444800))
        auth={"Authorization":"Basic test","origin":self.origin}
        self.enterContext(patch("backend.agentpulse.hosting.JUDGE_HASH",hashlib.sha256(b"Basic test").hexdigest()))
        self.module.judge_engine.client.transport=httpx.MockTransport(self.respond)
        self.assertEqual(self.c.get("/judge/").status_code,401)
        for path in ["/api/dashboard","/console","/api/external/agents"]:
            self.assertEqual(self.c.get(path,headers=auth).status_code,401)
        if self.module.dist.is_dir():
            self.assertEqual(self.c.get("/judge/",headers=auth).status_code,200)
            self.assertEqual(self.c.get("/judge/api/dashboard?environment=local").status_code,200)
            with self.c.websocket_connect("/judge/ws",headers={"host":self.host,"origin":self.origin,"cookie":"__Host-ap-judge="+self.c.cookies["__Host-ap-judge"]}) as ws:
                self.assertEqual(ws.receive_json()["event_type"],"connected")
        path="/judge/api/local/launch"
        self.assertEqual(self.c.post(path,headers=auth|{"origin":"https://other.example"}).status_code,403)
        result=self.c.post(path,headers=auth,json={"task":"Design a checklist"})
        self.assertEqual(result.status_code,202,result.text)
        rid=result.json()["trace_id"]
        self.assertNotIn(rid,self.c.get("/api/dashboard?environment=local",headers=self.auth).text)
        self.assertIn(rid,self.c.get("/judge/api/dashboard?environment=local",headers=auth).text)
        with patch("backend.agentpulse.hosting.JUDGE_END",0):
            self.assertEqual(self.c.get("/judge/",headers=auth).status_code,403)

    def test_provider_retry_and_copilot(self):
        def run(ws,path,body):
            response=self.c.post(path,json=body,headers=self.auth|{"origin":self.origin})
            self.assertEqual(response.status_code,202)
            rid=response.json()["trace_id"]
            events=[]
            for _ in range(80):
                e=ws.receive_json()
                events.append(e)
                if e["event_type"]=="workflow":
                    break
            trace=self.c.get("/api/traces/"+rid+"?environment=local",headers=self.auth).json()
            self.assertEqual(trace["workflow"]["scenario"],"gemini")
            self.assertIn("preview",[e["event_type"] for e in events])
            self.assertNotIn(os.environ["GEMINI_API_KEY"],json.dumps([events,trace]))
            return rid,trace
        with self.c.websocket_connect("/ws",headers=self.auth|{"host":self.host,"origin":self.origin}) as ws:
            rid,failed=run(ws,"/api/local/launch",{"task":"Design a checklist"})
            self.assertEqual(failed["incidents"][0]["category"],"rate_limit")
            self.assertIsNone(failed["spans"][-1]["output_tokens"])
            retry,trace=run(ws,"/api/local/retry/"+rid,{})
        self.assertEqual(trace["workflow"]["status"],"success")
        self.assertEqual(len(self.requests),7)
        self.assertEqual(self.requests[3]["upstream"],self.requests[4]["upstream"])
        self.assertEqual(len(self.requests[4]["upstream"]),3)
        recovery=self.c.get("/api/recovery",headers=self.auth).json()["items"][0]
        self.assertEqual(recovery["avoided"],3)
        self.assertEqual(recovery["retry"]["tokens"],54)
        response=self.c.post("/api/copilot",headers=self.auth,json={
            "question":"What did selective recovery avoid?","environment":"local","use_model":True}).json()
        self.assertIn(retry,response["traces"])
        self.assertIn("evidence selection",response["mode"])
