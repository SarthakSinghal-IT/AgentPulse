"""Exercise real Ollama without touching AgentPulse workspace data."""
import asyncio
import json
import os
import tempfile
from time import perf_counter
from unittest.mock import patch

from backend.agentpulse.local import Local
from backend.agentpulse.ollama import InferenceError
from backend.agentpulse.store import db, initialize, rows


async def verify(inject):
    async def observe(event):
        if event["event_type"] == "start":
            print("Starting", event["agent_id"], flush=True)

    initialize()
    engine = Local(observe)
    try:
        await engine.client.check()
    except InferenceError as exc:
        raise SystemExit(f"{engine.client.model} unavailable ({exc.category}). No workflow measured.") from exc
    print("Model", engine.client.model)
    started = perf_counter()
    fault = {"agent": "coding", "kind": "execution"} if inject else None
    trace = await engine.launch("Design a lightweight team release checklist with three acceptance criteria.", failure=fault)
    await engine.task
    with db() as conn:
        spans = rows(conn, "SELECT * FROM executions WHERE trace_id=? ORDER BY rowid", (trace,))
    print(f"Attempt duration {perf_counter()-started:.3f} s")
    if inject:
        with db() as conn:
            incident = conn.execute("SELECT category FROM incidents WHERE trace_id=?", (trace,)).fetchone()
        if not incident or incident[0] != "injected_execution":
            raise SystemExit("Expected a controlled failure. Check Ollama.")
        started = perf_counter()
        retry = await engine.launch(original=trace)
        await engine.task
        with db() as conn:
            recovered = rows(conn, "SELECT * FROM executions WHERE trace_id=? ORDER BY rowid", (retry,))
        if len(recovered) != 3 or json.loads(recovered[0]["input"])["upstream"]["planning"] != json.loads(spans[2]["output"])["text"][:850]:
            raise SystemExit("Recovery did not reuse the planned upstream output.")
        print(f"Retry duration {perf_counter()-started:.3f} s, 3 upstream calls avoided")
        spans = spans[:3]+recovered
    if len(spans) != 6 or any(s["status"] != "success" for s in spans):
        raise SystemExit("Incomplete workflow. "+str(spans[-1]["error_message"]))
    for s in spans:
        print(s["agent_id"], s["duration_ms"], "ms", s["input_tokens"], "in", s["output_tokens"], "out")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, AGENTPULSE_DB=directory+"/test.sqlite"):
        asyncio.run(verify(False))
        asyncio.run(verify(True))
