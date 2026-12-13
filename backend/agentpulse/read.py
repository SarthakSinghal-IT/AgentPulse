from math import ceil
import json
from datetime import datetime, timedelta, timezone
from statistics import mean

from .store import rows

WORKFLOWS = """
    SELECT workflows.*, CASE WHEN workflows.environment='local' THEN EXISTS (
        SELECT 1 FROM telemetry t WHERE t.trace_id=workflows.id AND t.environment='local'
        AND json_extract(t.payload,'$.metadata.stop_reason') IN ('length','limit','max_tokens')
    ) ELSE 0 END AS incomplete, coalesce(
        (SELECT trace_id FROM executions WHERE workflow_id=workflows.id ORDER BY start_at LIMIT 1),
        workflows.id
    ) AS trace_id FROM workflows
"""

def dataset(conn, env, minutes, trace_id=None):
    end = datetime.now(timezone.utc)
    start = end - timedelta(minutes=minutes)
    params = (env, start.isoformat())
    spans = rows(conn, "SELECT * FROM executions WHERE environment=? AND start_at>=? ORDER BY start_at DESC", params)
    workflows = rows(conn, WORKFLOWS + """
        WHERE environment=? AND (created_at>=? OR (environment='local' AND status='running'))
        ORDER BY created_at DESC
    """, params)
    incidents = rows(conn, """
        SELECT i.*, w.label, w.status AS workflow_status FROM incidents i
        LEFT JOIN executions e ON i.span_id=e.span_id AND i.trace_id=e.trace_id
        LEFT JOIN workflows w ON w.id=e.workflow_id
        WHERE i.environment=? ORDER BY i.timestamp DESC LIMIT 200
    """, (env,))
    agents = rows(conn, """
        SELECT * FROM agents WHERE (? IN ('demo','local') AND role!='External agent')
        OR id IN (SELECT DISTINCT agent_id FROM executions WHERE environment=?)
        ORDER BY rowid
    """, (env, env))
    events = [json.loads(row["payload"]) for row in conn.execute(
        "SELECT payload FROM telemetry WHERE environment=? ORDER BY timestamp DESC,rowid DESC LIMIT 25", (env,))]
    if trace_id:
        spans = rows(conn, "SELECT * FROM executions WHERE environment=? AND trace_id=? ORDER BY start_at DESC", (env, trace_id))
        incidents = rows(conn, "SELECT * FROM incidents WHERE environment=? AND trace_id=? ORDER BY timestamp DESC", (env, trace_id))
    result = summarize(spans, workflows, incidents, agents, events, start, end)
    result["environment"] = env
    if env == "local":
        result["inference"] = local_summary(conn, spans, trace_id, start)
        legacy = {w["id"] for w in workflows if w["incomplete"] and w["status"] == "success"}
        result["inference"]["legacy"] = len(legacy)
        for span in result["recent"]:
            span["incomplete"] = span["trace_id"] in legacy
    result["previous"] = None
    if not trace_id:
        previous = rows(conn, '''
            SELECT count(*) total, count(CASE WHEN status!='cancelled' THEN end_at END) completed, avg(CASE WHEN status!='cancelled' AND end_at IS NOT NULL THEN duration_ms END) latency,
                   sum(CASE WHEN status!='cancelled' AND end_at IS NOT NULL THEN input_tokens+output_tokens END) tokens,
                   sum(CASE WHEN status!='cancelled' AND end_at IS NOT NULL THEN estimated_cost END) cost,
                   100.0*sum(status='success')/nullif(count(CASE WHEN status!='cancelled' THEN end_at END),0) success_rate
            FROM executions WHERE environment=? AND start_at>=? AND start_at<?
        ''', (env, (start - timedelta(minutes=minutes)).isoformat(), start.isoformat()))[0]
        if previous["completed"]:
            result["previous"] = previous
    return result

def summarize(spans, workflows, incidents, agents, events, start, end):
    completed = [s for s in spans if s["end_at"] and s["status"] != "cancelled"]
    success = sum(s["status"] == "success" for s in completed)
    duration = (end - start).total_seconds() / 12
    series = [{"time": (start + timedelta(seconds=i * duration)).isoformat(),
               "success": 0, "failed": 0, "cost": 0, "tokens": 0} for i in range(12)]
    by_workflow = {}
    by_agent = {}
    histogram = [{"label": label, "count": 0} for label in ["< 500 ms", "0.5–1 s", "1–2 s", "2–5 s", "≥ 5 s"]]
    for span in completed:
        tokens = (span["input_tokens"] or 0) + (span["output_tokens"] or 0)
        cost = span["estimated_cost"]
        index = int((datetime.fromisoformat(span["end_at"]) - start).total_seconds() / duration)
        bucket = series[max(0, min(11, index))]
        bucket[span["status"]] = bucket.get(span["status"], 0) + 1
        bucket["cost"] += cost
        bucket["tokens"] += tokens
        for groups, key in ((by_agent, span["agent_id"]), (by_workflow, span["workflow_id"])):
            group = groups.setdefault(key, {"id": key, "cost": 0, "tokens": 0, "count": 0, "failed": 0, "latency": 0})
            group["cost"] += cost
            group["tokens"] += tokens
            group["count"] += 1
            group["failed"] += span["status"] == "failed"
            group["latency"] += span["duration_ms"] or 0
        elapsed = span["duration_ms"]
        if elapsed is None:
            continue
        histogram[sum(elapsed >= bound for bound in (500, 1000, 2000, 5000))]["count"] += 1
    latest = {}
    running = set()
    for span in spans:
        latest.setdefault(span["agent_id"], span)
        if span["status"] == "running":
            running.add(span["agent_id"])
    for agent in agents:
        key = agent["id"]
        agent["status"] = "running" if key in running else latest.get(key, {}).get("status", "idle")
        agent["stats"] = by_agent.get(key)
    cost = sum(s["estimated_cost"] for s in completed)
    durations = sorted(s["duration_ms"] for s in completed if s["duration_ms"] is not None)
    def percentile(p):
        return durations[ceil(len(durations)*p/100)-1] if durations else None
    return {
        "p50": percentile(50), "p95": percentile(95),
        "slow": sum(ms >= 2000 for ms in durations),
        "over_budget": sum(s["estimated_cost"] >= .12 for s in completed),
        "expensive": sorted(completed, key=lambda s: -s["estimated_cost"])[:5],
        "metrics": {"agents": len(agents), "active": len(running), "total": len(spans), "success": success,
                    "failed": sum(s["status"] == "failed" for s in completed),
                    "success_rate": success * 100 / len(completed) if completed else 0,
                    "latency": round(mean(durations)) if durations else 0,
                    "tokens": sum((s["input_tokens"] or 0) + (s["output_tokens"] or 0) for s in completed),
                    "cost": cost, "average_cost": cost / len(completed) if completed else 0},
        "series": series, "agents": agents, "incidents": incidents, "events": events,
        "workflows": workflows, "recent": spans[:12], "histogram": histogram,
        "by_agent": sorted(by_agent.values(), key=lambda group: -group["cost"]),
        "by_workflow": sorted(by_workflow.values(), key=lambda group: -group["cost"]),
    }

def diagnose(data, question, trace=None):
    question = question.lower()
    agents = data["by_agent"]
    incidents = data["incidents"]
    names = {a["id"]: a["name"] for a in data["agents"]}
    name = lambda group: names.get(group["id"], group["id"])
    if trace:
        incidents = [item for item in incidents if item["trace_id"] == trace]
    if any(word in question for word in ("least", "reliable", "reliability")) and agents:
        agent = max(agents, key=lambda a: a["failed"] / a["count"])
        return f"{name(agent)} recorded {agent['failed']} failures across {agent['count']} completed spans, the highest failure rate in the selected range."
    if "token" in question and agents:
        agent = max(agents, key=lambda a: a["tokens"])
        return f"{name(agent)} used {agent['tokens']:,} input and output tokens across {agent['count']} completed spans, the most in the selected range."
    if "latency" in question and agents:
        agent = max(agents, key=lambda a: a["latency"] / a["count"])
        return f"{name(agent)} has the highest mean span latency at {agent['latency'] / agent['count']:,.0f} ms across {agent['count']} completed spans. Inspect its slow spans in Traces."
    if any(word in question for word in ("optimize", "cost", "budget")) and agents:
        agent = agents[0]
        return f"{name(agent)} accounts for ${agent['cost']:.3f} of estimated cost across {agent['count']} completed spans. Start by reducing repeated context and setting output token limits on that agent."
    failure = next((item for item in incidents if item["category"] != "budget"), None)
    if failure:
        return f"{names.get(failure['agent_id'], failure['agent_id'])} failed in trace {failure['trace_id']}. {failure['message']} Likely cause: {failure['root_cause']} {failure['action']}"
    return "There are no recorded failures for this selection. Ask about tokens, latency, estimated cost, or reliability to analyze completed spans."


def local_summary(conn, spans, trace, start):
    ended = [s for s in spans if s["end_at"] and s["status"] != "cancelled"]
    ids = {(s["trace_id"], s["span_id"]) for s in ended}
    query = "SELECT payload FROM telemetry WHERE environment='local' AND "
    where = "trace_id=?" if trace else "timestamp>=?"
    longest = max((s for s in ended if s["duration_ms"] is not None),
                  key=lambda s: s["duration_ms"], default=None)
    slowest = ""
    generated = nanos = 0
    for row in conn.execute(query+where, (trace or start.isoformat(),)):
        e = json.loads(row[0])
        meta = e["metadata"]
        if e["event_type"] != "finish" or (e["trace_id"], e["span_id"]) not in ids:
            continue
        if longest and e["span_id"] == longest["span_id"]:
            slowest = f'{e["agent_id"]} was slowest at {longest["duration_ms"]} ms in {e["trace_id"]}.'
            if "load_duration" in meta:
                slowest += f' Model load took {meta["load_duration"]/1e6:.1f} ms.'
            if "ttft_ms" in meta:
                slowest += f' First output arrived after {meta["ttft_ms"]} ms.'
            slowest += " These times overlap. A cause is unconfirmed."
        if meta.get("eval_duration") and "eval_count" in meta:
            generated += meta["eval_count"]
            nanos += meta["eval_duration"]
    return dict(slowest=slowest, slowest_trace=longest["trace_id"] if longest else None,
                prompt=sum(s["input_tokens"] or 0 for s in ended),
                generated=sum(s["output_tokens"] or 0 for s in ended),
                missing=sum(s["input_tokens"] is None or s["output_tokens"] is None for s in ended),
                speed=round(generated*1e9/nanos, 2) if nanos else None,
                duration=sum(s["duration_ms"] or 0 for s in ended),
                timed=sum(s["duration_ms"] is not None for s in ended))
