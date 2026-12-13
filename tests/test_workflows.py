import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.agentpulse.main import app
from sdk.client import Client


class AgentPulseTest(unittest.TestCase):
    def setUp(self):
        self.storage = tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        self.path = Path(self.storage.name) / "telemetry.sqlite"
        env = patch.dict("os.environ", {"AGENTPULSE_DB": str(self.path)})
        env.start()
        self.addCleanup(env.stop)

    def launch(self, client, ws, scenario, inject=False):
        res = client.post("/api/demo/launch", json={"scenario": scenario})
        self.assertEqual(res.status_code, 202)
        trace_id = res.json()["trace_id"]
        first = ws.receive_json()
        self.assertEqual((first["trace_id"], first["event_type"]), (trace_id, "start"))
        if inject:
            self.assertEqual(client.post("/api/demo/inject").status_code, 200)
        return trace_id, self.events(ws, trace_id, first)

    def events(self, ws, trace_id, first=None):
        events = [first] if first else []
        for _ in range(30):
            event = ws.receive_json()
            if event.get("trace_id") == trace_id:
                events.append(event)
                if event["event_type"] == "workflow":
                    return events
        self.fail("No terminal workflow event arrived")

    def test_success_metrics_filter_and_persistence(self):
        with TestClient(app) as client, client.websocket_connect("/ws") as ws:
            self.assertEqual(ws.receive_json()["event_type"], "connected")
            trace_id, events = self.launch(client, ws, "success")
            self.assertEqual(events[-1]["status"], "success")
            self.assertEqual(sum(e["event_type"] == "handoff" for e in events), 5)
            self.assertEqual(len(client.get("/api/traces", params={"q":trace_id,"status":"success","sort":"duration"}).json()), 6)
            self.assertEqual(client.get("/api/traces", params={"q":trace_id,"status":"failed"}).json(), [])
            metrics = client.get("/api/dashboard").json()["metrics"]
            with sqlite3.connect(self.path) as conn:
                total, success, failed, tokens, cost, latency = conn.execute("""
                    SELECT count(*),sum(status='success'),sum(status='failed'),
                           sum(input_tokens+output_tokens),sum(estimated_cost),avg(duration_ms)
                    FROM executions WHERE environment='demo'
                """).fetchone()
            self.assertEqual((metrics["total"],metrics["success"],metrics["failed"],metrics["tokens"],metrics["latency"]),
                             (total,success,failed,tokens,round(latency)))
            self.assertAlmostEqual(metrics["cost"], cost)
            self.assertAlmostEqual(metrics["success_rate"], 100*success/total)
        with TestClient(app) as client:
            self.assertEqual(client.get(f"/api/traces/{trace_id}").json()["events"], events)

    def test_failure_acknowledge_retry_and_reset(self):
        with TestClient(app) as client, client.websocket_connect("/ws") as ws:
            ws.receive_json()
            trace_id, events = self.launch(client, ws, "failure")
            self.assertEqual((events[-1]["status"],events[-1]["agent_id"]), ("failed","coding"))
            incident = next(i for i in client.get("/api/incidents").json() if i["trace_id"] == trace_id)
            detail = client.get("/api/traces/"+trace_id).json()
            self.assertEqual(detail["incidents"][0]["id"], incident["id"])
            self.assertEqual(detail["incidents"][0]["workflow_status"], "failed")
            self.assertEqual(incident["category"], "timeout")
            self.assertEqual(client.patch("/api/incidents/"+incident["id"], json={"status":"acknowledged"}).json()["status"],"acknowledged")
            answer = client.post("/api/copilot", json={"trace_id":trace_id,"question":"Why did it fail?"}).json()["answer"]
            self.assertIn(trace_id, answer)
            self.assertIn("deadline", answer)
            recovery = client.post("/api/demo/retry/"+trace_id).json()["trace_id"]
            replay = self.events(ws, recovery)
            self.assertEqual(replay[0]["event_type"], "retry")
            self.assertEqual(replay[1]["agent_id"], "coding")
            self.assertEqual(replay[-1]["status"], "success")
            self.assertEqual(ws.receive_json()["event_type"], "incident_update")
            self.assertEqual(next(i for i in client.get("/api/incidents").json() if i["id"]==incident["id"])["status"],"resolved")
            self.assertEqual(client.post("/api/demo/reset").status_code, 200)
            self.assertEqual(client.get("/api/traces/"+trace_id).status_code,404)

    def test_injected_failure_and_manual_resolve(self):
        with TestClient(app) as client, client.websocket_connect("/ws") as ws:
            ws.receive_json()
            trace_id, events = self.launch(client, ws, "success", inject=True)
            self.assertEqual(events[-1]["status"],"failed")
            incident = next(i for i in client.get("/api/incidents").json() if i["trace_id"]==trace_id)
            self.assertEqual(incident["category"],"invalid_output")
            self.assertEqual(client.patch("/api/incidents/"+incident["id"],json={"status":"resolved"}).json()["status"],"resolved")

    def test_expensive_workflow_budget_and_latency(self):
        with TestClient(app) as client, client.websocket_connect("/ws") as ws:
            ws.receive_json()
            trace_id, events = self.launch(client, ws, "expensive")
            self.assertEqual(events[-1]["status"],"success")
            spans = client.get("/api/traces/"+trace_id).json()["spans"]
            self.assertTrue(all(span["duration_ms"]>=2000 for span in spans))
            self.assertTrue(any(i["category"]=="budget" and i["trace_id"]==trace_id for i in client.get("/api/incidents").json()))
            self.assertTrue(any(g["id"]==trace_id and g["cost"]>.5 for g in client.get("/api/analytics").json()["by_workflow"]))

    def test_external_ingestion_duplicate_and_isolation(self):
        with TestClient(app) as client, client.websocket_connect("/ws") as ws:
            ws.receive_json()
            context=dict(trace_id="outside",workflow_id="outside",span_id="span",agent_id="external-test")
            finish=Client.event(**context,event_type="finish",status="failed",duration_ms=50,
                                input_tokens=20,output_tokens=5,estimated_cost=.04,
                                error_message="Dependency offline",metadata={"category":"dependency"})
            self.assertTrue(client.post("/api/telemetry",json=finish).json()["accepted"])
            self.assertEqual(ws.receive_json()["event_id"],finish["event_id"])
            self.assertFalse(client.post("/api/telemetry",json=finish).json()["accepted"])
            start=Client.event(**context,event_type="start",status="running")
            client.post("/api/telemetry",json=start)
            trace=client.get("/api/traces/outside?environment=external").json()
            self.assertEqual(len(trace["events"]),2)
            self.assertEqual(trace["spans"][0]["status"],"failed")
            self.assertEqual(client.get("/api/dashboard?environment=external").json()["metrics"]["tokens"],25)
            self.assertEqual(client.get("/api/traces/outside").status_code,404)
            self.assertEqual(client.post("/api/demo/reset").status_code,200)
            self.assertEqual(client.get("/api/traces/outside?environment=external").status_code,200)
            self.assertEqual(client.post("/api/telemetry",json={"event_id":"bad"}).status_code,422)


if __name__ == "__main__":
    unittest.main()
