"""Run from the repository root with python -m tests.showcase."""
import json
import os
import subprocess
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.agentpulse.main import app


def capture():
    snapshots = []
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["event_type"] == "connected"
        run = client.post("/api/demo/launch", json={"scenario": "success"}).json()["trace_id"]
        for stage in ("running", "failed", "retry", "success"):
            for _ in range(32):
                event = ws.receive_json()
                if event.get("trace_id") != run:
                    continue
                if stage == "running" and event["event_type"] == "start" and event["agent_id"] == "research":
                    break
                if stage == "retry" and event["event_type"] == "start":
                    break
                if event["event_type"] == "workflow" and event["status"] == stage:
                    break
            else:
                raise AssertionError(stage)
            trace = client.get("/api/traces/"+run).json()
            data = client.get("/api/dashboard").json()
            snapshots.append(dict(stage=stage, trace=trace, data=data))
            if stage == "running":
                assert client.post("/api/demo/inject").is_success
            if stage == "failed":
                run = client.post("/api/demo/retry/"+run).json()["trace_id"]
    return snapshots


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, AGENTPULSE_DB=folder+"/test.sqlite"):
        subprocess.run(["node", "check.mjs", "--live"], cwd="frontend", check=True,
                       input=json.dumps(capture()), text=True)
