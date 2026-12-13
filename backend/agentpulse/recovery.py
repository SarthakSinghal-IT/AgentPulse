"""Read-only recovery projections. A retry is an attempt, not a new full run."""
import json
from datetime import datetime, timedelta, timezone
from .store import AGENTS, rows


def interval(start, end):
    if start and end:
        ms = round((datetime.fromisoformat(end)-datetime.fromisoformat(start)).total_seconds()*1000)
        return ms if ms >= 0 else None


def recoveries(conn, env, minutes, trace_id=None):
    empty = {"items": [], "completed": 0, "successes": 0, "complete_outputs": 0, "incomplete_outputs": 0, "comparable": 0}
    if env == "external":
        return empty
    now = datetime.now(timezone.utc)
    cutoff = (now-timedelta(minutes=minutes)).isoformat()
    attempts = rows(conn, """
        SELECT w.id,w.label,w.status,w.created_at,w.retry_of,w.retry_agent,l.task,l.model,l.reused,
               min(e.start_at) AS started, max(e.end_at) AS ended,
               group_concat(e.agent_id || '=' || e.status) agent_ids, max(e.error_message) failure, count(e.span_id) calls, count(e.end_at) finished,
               sum(e.input_tokens) prompt,sum(e.output_tokens) generated,
               count(e.input_tokens + e.output_tokens) reported,
               count(e.duration_ms) timed, sum(e.status='success') succeeded
        FROM workflows w LEFT JOIN local_runs l ON l.trace_id=w.id
        LEFT JOIN executions e ON e.trace_id=w.id AND e.environment=w.environment
        WHERE w.environment=? GROUP BY w.id ORDER BY w.created_at, w.rowid
    """, (env,))
    if not any(w["retry_of"] for w in attempts):
        return empty
    incomplete = {r[0] for r in conn.execute("""
        SELECT DISTINCT trace_id FROM telemetry WHERE environment='local'
        AND json_extract(payload,'$.metadata.stop_reason') IN ('length','max_tokens','limit')
    """)} if env == "local" else set()
    by_id, full = {}, {}
    result = []
    for run in attempts:
        rid = run["id"]
        by_id[rid] = run
        ended = run["calls"] and run["finished"] == run["calls"] and run["status"] != "running"
        run["duration_ms"] = interval(run["started"], run["ended"]) if ended and run["timed"] == run["calls"] else None
        run["tokens"] = (run["prompt"] or 0)+(run["generated"] or 0) if run["prompt"] is not None or run["generated"] is not None else None
        run["partial"] = run["reported"] != run["calls"]
        run["incomplete"] = rid in incomplete
        key = (run["task"] or run["label"], run["model"])
        if not run["retry_of"]:
            if (run["status"] == "success" and run["succeeded"] == len(AGENTS) == run["calls"]
                    and run["duration_ms"] is not None and rid not in incomplete):
                full.setdefault(key, []).append(run)
            continue
        if not trace_id and not cutoff <= run["created_at"] <= now.isoformat():
            continue
        chain = [run]
        seen = {rid}
        while chain[0]["retry_of"] in by_id and chain[0]["retry_of"] not in seen:
            parent = by_id[chain[0]["retry_of"]]
            seen.add(parent["id"])
            chain.insert(0, parent)
        if len(chain) < 2 or chain[0]["retry_of"]:
            continue
        root = chain[0]
        reused = json.loads(run["reused"] or "{}")
        if trace_id and trace_id not in seen:
            continue
        baseline = next((w for w in reversed(full.get(key, []))
                         if root["started"] and w["ended"] <= root["started"] and root["model"] == run["model"]), None)
        executed = dict(pair.split("=", 1) for pair in (run["agent_ids"] or "").split(",") if pair)
        # Actual spans take precedence over a conflicting source reference.
        reused = {a: src for a, src in reused.items() if a in AGENTS and a not in executed}
        states = {}
        blocked = False
        for agent in AGENTS:
            state = executed.get(agent, "reused" if agent in reused else "blocked" if blocked else "not_executed")
            states[agent] = state
            blocked |= state == "failed"
        output_complete = (run["status"] == "success" and bool(ended) and not run["incomplete"]
                           and run["succeeded"] == run["calls"] and executed.get("reporting") == "success"
                           and not any(ref in incomplete for ref in reused.values()))
        comparable = bool(output_complete and baseline and run["duration_ms"] is not None)
        def summary(attempt):
            return {k: attempt[k] for k in ("id","status","started","ended","duration_ms","tokens","partial","incomplete","calls")}
        durations = [a["duration_ms"] for a in chain]
        totals = [a["tokens"] for a in chain if a["tokens"] is not None]
        result.append(dict(label=run["label"], failure=chain[-2]["failure"],
                           executed=list(executed), states=states,
                           output_complete=output_complete, comparable=comparable, model=run["model"], agent=run["retry_agent"],
                           original=summary(root), failed=summary(chain[-2]), retry=summary(run),
                           baseline=summary(baseline) if baseline else None,
                           chain=[summary(a) for a in chain],
                           avoided=len(reused) if env == "local" else None, reused=reused,
                           end_to_end_ms=interval(root["started"], run["ended"]) if ended else None,
                           work_ms=sum(durations) if None not in durations else None,
                           tokens=sum(totals) if totals else None, partial=any(a["partial"] for a in chain)))
    completed = [r for r in result if r["retry"]["status"] in ("success","failed")]
    successes = [r for r in completed if r["retry"]["status"] == "success"]
    return dict(items=result[::-1], completed=len(completed), successes=len(successes),
                complete_outputs=sum(r["output_complete"] for r in successes),
                incomplete_outputs=sum(not r["output_complete"] for r in successes),
                comparable=sum(r["comparable"] for r in completed))

def attach_recoveries(conn, env, incidents):
    """Follow nested retries even when the successful descendant is outside the dashboard range."""
    if not incidents or env == "external":
        return
    successful = {}
    for row in rows(conn, """
        WITH RECURSIVE links(id, parent, started) AS (
            SELECT id, retry_of, created_at FROM workflows
            WHERE environment=? AND status='success' AND retry_of IS NOT NULL
            UNION
            SELECT links.id, w.retry_of, links.started FROM links JOIN workflows w ON links.parent=w.id
            WHERE w.environment=? AND w.retry_of IS NOT NULL
        ) SELECT id, parent FROM links ORDER BY started
    """, (env, env)):
        successful[row["parent"]] = row["id"]
    for item in incidents:
        item["recovery_id"] = successful.get(item["trace_id"])
