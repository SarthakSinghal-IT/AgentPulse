import asyncio
import random
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .store import AGENTS, Event, db, ingest, now

SCENARIOS = {
    "success": "Successful workflow",
    "failure": "Agent failure and recovery",
    "expensive": "High cost and latency",
}
REQUESTS = ("Generate a launch readiness brief", "Review API migration risks", "Audit release dependencies",
            "Summarize product telemetry", "Prepare a service health report", "Build a deployment checklist")
OUTPUTS = (
    "Request routed to the research agent", "Collected release evidence and dependencies",
    "Defined an implementation and validation plan", "Prepared the release readiness artifact",
    "Validated the artifact against all acceptance criteria", "Release brief ready for review",
)

def event(run, agent, span, parent, kind, status, timestamp=None, **fields):
    return Event(event_id=uuid4().hex, trace_id=run, span_id=span, parent_span_id=parent,
                 workflow_id=run, agent_id=agent, event_type=kind, status=status,
                 timestamp=timestamp or now(), environment="demo", **fields)

def report(run, agent, span, parent, status, elapsed, index, expensive, timestamp=None, category="timeout"):
    tokens = (170 + index * 95 + elapsed // 9) * (24 if expensive else 1)
    output = tokens // 3
    message = {"timeout": "Agent exceeded its execution deadline.", "invalid_output": "Verification rejected the output schema."}
    return event(run, agent, span, parent, "finish", status, timestamp, duration_ms=elapsed,
                 input_tokens=tokens, output_tokens=output,
                 estimated_cost=round(tokens * .000004 + output * .000012, 6),
                 error_message=message.get(category, "Execution interrupted.") if status == "failed" else None,
                 metadata={"output": OUTPUTS[index] if status == "success" else None, "category": category})

def seed(force=False):
    with db() as conn:
        if not force and conn.execute("SELECT 1 FROM workflows WHERE environment='demo' LIMIT 1").fetchone():
            return
        rng = random.Random(42)
        base = datetime.now(timezone.utc)
        schedule = [4, 7, 5, 10, 6, 13, 8, 10, 15, 9, 14, 11]
        for bucket, count in enumerate(schedule):
            for item in range(count):
                n = bucket * 19 + item
                run = uuid4().hex[:12]
                start = base - timedelta(minutes=(11 - bucket) * 5 + (count - item) * 4 / count, seconds=10)
                label = REQUESTS[n % len(REQUESTS)]
                conn.execute("INSERT INTO workflows VALUES (?,?,?,?,?,?,?,?)",
                             (run, label, "success", "demo", start.isoformat(), "running", None, None))
                parent = None
                failed = n % 17 == 5 or n % 31 == 3
                for i, agent in enumerate(AGENTS):
                    span = f"{run}-{agent}"
                    elapsed = rng.randrange(180, 1550)
                    if parent:
                        ingest(conn, event(run, agent, span, parent, "handoff", "running",
                                           start - timedelta(milliseconds=35),
                                           metadata={"from": list(AGENTS)[i - 1], "latency_ms": 35}))
                    ingest(conn, event(run, agent, span, parent, "start", "running", start, metadata={"input": label}))
                    start += timedelta(milliseconds=elapsed)
                    status = "failed" if failed and i == 3 else "success"
                    ingest(conn, report(run, agent, span, parent, status, elapsed, i, False, start))
                    if status == "failed":
                        break
                    parent = span
                    start += timedelta(milliseconds=35)
                ingest(conn, event(run, agent, span, parent, "workflow", status, start))

class Demo:
    def __init__(self, publish):
        self.publish = publish
        self.tasks = {}
        self.injections = set()

    def launch(self, scenario, label, retry_of=None, retry_agent=None):
        run = uuid4().hex[:12]
        with db() as conn:
            conn.execute("INSERT INTO workflows VALUES (?,?,?,?,?,?,?,?)",
                         (run, label, scenario, "demo", now(), "running", retry_of, retry_agent))
        task = asyncio.create_task(self.execute(run, scenario, label, retry_of, retry_agent))
        self.tasks[run] = task
        task.add_done_callback(lambda finished: self.tasks.pop(run, None))
        return run

    async def emit(self, value):
        with db() as conn:
            payload = ingest(conn, value)
        if payload:
            await self.publish(payload)

    async def execute(self, run, scenario, label, retry_of, retry_agent):
        parent = None
        agents = list(AGENTS)
        first = agents.index(retry_agent) if retry_agent in AGENTS else 0
        if retry_of:
            await self.emit(event(run, agents[first], f"{run}-{agents[first]}", None, "retry", "running",
                                  metadata={"retry_of": retry_of}))
        for index in range(first, len(agents)):
            agent = agents[index]
            span = f"{run}-{agent}"
            if parent:
                await self.emit(event(run, agent, span, parent, "handoff", "running",
                                      metadata={"from": agents[index - 1], "latency_ms": 45}))
                await asyncio.sleep(.045)
            started = asyncio.get_running_loop().time()
            await self.emit(event(run, agent, span, parent, "start", "running",
                                  metadata={"input": label if index == first else OUTPUTS[index - 1]}))
            await asyncio.sleep(2.1 if scenario == "expensive" else .82)
            elapsed = round((asyncio.get_running_loop().time() - started) * 1000)
            status = "failed" if run in self.injections or (scenario == "failure" and agent == "coding") else "success"
            category = "invalid_output" if run in self.injections else "timeout"
            self.injections.discard(run)
            await self.emit(report(run, agent, span, parent, status, elapsed, index, scenario == "expensive", category=category))
            if status == "failed":
                break
            parent = span
        await self.emit(event(run, agent, span, parent, "workflow", status,
                              metadata={"output": OUTPUTS[-1] if status == "success" else None}))
        if retry_of and status == "success":
            with db() as conn:
                conn.execute("UPDATE incidents SET status='resolved' WHERE trace_id=?", (retry_of,))
            await self.publish({"event_type": "incident_update", "environment": "demo"})

    async def stop(self):
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.injections.clear()
