import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from backend.agentpulse.answers import answer
from backend.agentpulse.local import ORDER
from backend.agentpulse.main import app, local
from backend.agentpulse.ollama import Ollama
from backend.agentpulse.store import db, initialize


class EditionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, AGENTPULSE_DB=directory+"/edition.db",
                                     AGENTPULSE_MODEL="qwen3:4b", AGENTPULSE_MAX_TOKENS="410"))
        self.requests = []
        self.reason = "stop"
        self.pieces = ['{"answer":"# Result"}']
        self.enterContext(patch.object(local, "client", Ollama(httpx.MockTransport(self.respond))))
        self.client = self.enterContext(TestClient(app))
        self.ws = self.enterContext(self.client.websocket_connect("/ws"))
        self.assertEqual(self.ws.receive_json()["event_type"], "connected")

    async def respond(self, request):
        if request.url.path == "/api/tags":
            return httpx.Response(200,json={"models":[{"name":"qwen3:4b"}]})
        self.requests.append(json.loads(request.content))
        frames = [{"message":{"thinking":"PRIVATE", "content":v},"done":False} for v in self.pieces]
        frames.append({"done":True,"done_reason":self.reason,"eval_count":7,"prompt_eval_count":11})
        return httpx.Response(200,text="\n".join(map(json.dumps,frames)))

    def run_trace(self, task="Objective", failure=None, retry=None):
        if retry:
            result = self.client.post("/api/local/retry/"+retry)
        else:
            result = self.client.post("/api/local/launch",json={"task":task,"failure":failure})
        self.assertEqual(result.status_code,202,result.text)
        rid = result.json()["trace_id"]
        for _ in range(300):
            msg = self.ws.receive_json()
            self.assertNotIn("PRIVATE",json.dumps(msg))
            if msg["event_type"] == "workflow":
                break
        return self.client.get("/api/traces/"+rid+"?environment=local").json()

    def test_thinking_and_handoffs(self):
        self.pieces = ["<th","ink>PRIVATE</th","ink>",'{"answer":"# Result"}']
        trace = self.run_trace()
        self.assertNotIn("PRIVATE",json.dumps(trace))
        self.assertEqual(trace["workflow"]["status"],"success")
        self.assertEqual(len(self.requests),6)
        first = self.requests[0]
        self.assertFalse(first["think"])
        self.assertIn("/no_think",first["messages"][0]["content"])
        self.assertEqual(first["options"]["num_predict"],410)
        self.assertEqual(first["format"]["required"],["answer"])
        upstream = json.loads(self.requests[-1]["messages"][1]["content"])["upstream"]
        self.assertEqual(upstream,dict.fromkeys(ORDER[:5],"# Result"))

    def test_partial_and_orphan_tags(self):
        for raw in ["<think>PRIVATE</think>Answer","PRIVATE</think>Answer",
                    '{"answer":"<think>PRIVATE</think>Answer"}',
                    '{"answer":"PRIVATE</think>Answer"}']:
            for i in range(len(raw)):
                self.assertNotIn("PRIVATE",answer(raw[:i]))
            self.assertEqual(answer(raw,True),"Answer")
        self.assertFalse(answer("<think>unfinished",True))
        self.assertFalse(answer("Okay, the user wants",True))

    def test_live_markdown_blocks(self):
        self.pieces = ['{"answer":["# Plan",','"1. First","2. Second"]}']
        self.assertEqual(answer(self.pieces[0]), "# Plan")
        trace = self.run_trace()
        self.assertEqual(json.loads(trace["spans"][-1]["output"])["text"], "# Plan\n1. First\n2. Second")

    def test_length_failure_preserves_counts(self):
        self.reason="length"
        trace=self.run_trace()
        self.assertEqual(len(self.requests),1)
        self.assertEqual(trace["incidents"][0]["category"],"truncated")
        self.assertEqual(trace["spans"][0]["output_tokens"],7)
        self.assertIsNone(trace["spans"][0]["output"])
        self.assertEqual(trace["workflow"]["status"],"failed")

    def test_all_targets_and_fault_types(self):
        for index, agent in enumerate(ORDER):
            for kind in ("timeout","execution"):
                failure={"agent":agent,"kind":kind}
                trace=self.run_trace(failure=failure)
                self.assertEqual(trace["failure"],failure)
                self.assertEqual(len(trace["spans"]),index+1)
                self.assertEqual(trace["incidents"][0]["category"],"injected_"+kind)
                self.assertEqual(trace["incidents"][0]["agent_id"],agent)
        self.assertEqual(self.client.post("/api/local/launch",json={"task":"x","failure":{"agent":"unknown"}}).status_code,422)

    def test_recovery_matching_and_isolation(self):
        base=self.run_trace()
        self.run_trace(task="Other task")
        failure=self.run_trace(failure={"agent":"verification","kind":"timeout"})
        retry=self.run_trace(retry=failure["workflow"]["id"])
        data=self.client.get("/api/recovery").json()
        self.assertEqual((data["successes"],data["completed"]),(1,1))
        row=data["items"][0]
        self.assertEqual(row["avoided"],4)
        self.assertEqual(row["original"],row["failed"])
        self.assertEqual(row["retry"]["id"],retry["workflow"]["id"])
        self.assertEqual(row["baseline"]["id"],base["workflow"]["id"])
        self.assertEqual(row["tokens"],7*18)
        self.assertEqual(row["retry"]["tokens"],2*18)
        self.assertGreaterEqual(row["end_to_end_ms"],row["work_ms"])
        self.assertEqual(self.client.get("/api/recovery?environment=external").json()["items"],[])
        self.assertEqual(self.client.get("/api/recovery?environment=demo").json()["items"],[])

    def test_no_benchmark_and_nested_attempts(self):
        self.run_trace(task="Different objective")
        failed=self.run_trace(failure={"agent":"coding","kind":"execution"})
        self.reason="length"
        second=self.run_trace(retry=failed["workflow"]["id"])
        self.reason="stop"
        third=self.run_trace(retry=second["workflow"]["id"])
        data=self.client.get("/api/recovery").json()
        self.assertEqual((data["successes"],data["completed"]),(1,2))
        item=next(r for r in data["items"] if r["retry"]["id"]==third["workflow"]["id"])
        self.assertIsNone(item["baseline"])
        self.assertEqual(item["failed"]["id"],second["workflow"]["id"])
        self.assertEqual(item["original"]["id"],failed["workflow"]["id"])
        self.assertEqual(len(item["chain"]),3)

    def test_upgrade_and_legacy_truncated_input(self):
        failed=self.run_trace(failure={"agent":"research","kind":"timeout"})
        rid=failed["workflow"]["id"]
        with db() as conn:
            conn.execute("DROP TABLE fault_plans")
            conn.execute("""UPDATE telemetry SET payload=json_set(payload,'$.metadata.stop_reason','length')
                         WHERE trace_id=? AND json_extract(payload,'$.event_type')='finish'
                         AND json_extract(payload,'$.agent_id')='orchestrator'""",(rid,))
            count=conn.execute("SELECT count(*) FROM executions").fetchone()[0]
        initialize()
        initialize()
        with db() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM executions").fetchone()[0],count)
        self.assertTrue(self.client.get("/api/dashboard?environment=local").json()["workflows"][0]["incomplete"])
        self.assertTrue(any(s["incomplete"] for s in self.client.get("/api/traces?environment=local").json()))
        self.assertEqual(self.client.post("/api/local/retry/"+rid).status_code,409)

    def test_v5_all_workflows_and_original_recovery_evidence(self):
        attempts = []
        for agent in ("research", "coding"):
            failed = self.run_trace(failure={"agent": agent, "kind": "execution"})["workflow"]["id"]
            attempts.append(self.run_trace(retry=failed)["workflow"]["id"])
        query = {"environment": "local", "question": "What did selective recovery avoid?"}
        result = self.client.post("/api/copilot", json=query).json()
        self.assertTrue(set(attempts).issubset(result["traces"]))
        self.assertIn("4 upstream calls avoided", result["answer"])
        scoped = self.client.post("/api/copilot", json=dict(query, trace_id=failed)).json()
        self.assertIn(attempts[-1], scoped["traces"])
        self.assertNotIn(attempts[0], scoped["traces"])

    def test_v5_historical_success_is_distinct_from_complete_output(self):
        self.run_trace()
        failed = self.run_trace(failure={"agent": "coding", "kind": "timeout"})
        retry = self.run_trace(retry=failed["workflow"]["id"])["workflow"]["id"]
        self.assertEqual(self.client.get("/api/recovery").json()["comparable"], 1)
        with db() as conn:
            conn.execute("""UPDATE telemetry SET payload=json_set(payload,'$.metadata.stop_reason','length')
                         WHERE trace_id=? AND json_extract(payload,'$.event_type')='finish'""", (retry,))
        report = self.client.get("/api/recovery").json()
        self.assertEqual([report[k] for k in ("completed", "successes", "complete_outputs",
                                            "incomplete_outputs", "comparable")], [1, 1, 0, 1, 0])
        self.assertEqual(report["items"][0]["retry"]["id"], retry)

    def test_v6_history_range_states_and_nested_lineage(self):
        from datetime import datetime, timedelta, timezone
        def ago(days):
            return (datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        # Keep a successful retry outside the selected week.
        old=self.run_trace(failure={"agent":"verification","kind":"execution"})
        old_retry=self.run_trace(retry=old["workflow"]["id"])
        with db() as conn:
            conn.execute("UPDATE workflows SET created_at=? WHERE environment='local'",(ago(9),))
        failed=self.run_trace(failure={"agent":"coding","kind":"execution"})["workflow"]["id"]
        self.reason="length"
        bad=self.run_trace(retry=failed)["workflow"]["id"]
        self.reason="stop"
        good=self.run_trace(retry=bad)["workflow"]["id"]
        with db() as conn:
            for days,rid in enumerate((good,bad,failed),2):
                conn.execute("UPDATE workflows SET created_at=? WHERE id=?",(ago(days),rid))
        for q in ("What did selective recovery avoid?", "How many upstream calls were saved?", "What work did we reuse?"):
            r=self.client.post("/api/copilot",json=dict(environment="local",minutes=10080,question=q)).json()
            self.assertEqual(r["recovery"]["avoided"],6)
            self.assertEqual(r["recovery"]["failed"],1)
            self.assertEqual(r["recovery"]["successes"],1)
            self.assertNotIn(old_retry["workflow"]["id"],r["traces"])
        self.assertFalse(self.client.get('/api/recovery?minutes=60').json()['items'])
        items=self.client.get('/api/recovery?minutes=10080').json()['items']
        self.assertEqual(list(items[0]["states"].values()),["reused"]*3+["success"]*3)
        self.assertEqual(list(items[1]["states"].values()),["reused"]*3+["failed","blocked","blocked"])
        self.assertEqual(self.client.get('/api/traces/'+failed+'?environment=local').json()['incidents'][0]['recovery_id'],good)
