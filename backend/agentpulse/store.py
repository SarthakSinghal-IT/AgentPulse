import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, Field
from typing import Literal

AGENTS = {
    "orchestrator": ("Orchestrator", "Workflow coordination"),
    "research": ("Research", "Context enrichment"),
    "planning": ("Planning", "Task decomposition"),
    "coding": ("Coding", "Implementation"),
    "verification": ("Verification", "Output validation"),
    "reporting": ("Reporting", "Final synthesis"),
}
CAUSES = {
    "rate_limit": ("Gemini quota exhausted.", "Check the project quota and wait before selective retry."),
    "credentials": ("Gemini access unavailable.", "Check the server API key and project permissions."),
    "blocked": ("Gemini declined generation.", "Review the task and supplied context before a new run."),
    "truncated": ("The model reached its output limit.", "Shorten the task or increase AGENTPULSE_MAX_TOKENS and restart before retrying."),
    "injected_timeout": ("Controlled timeout demonstration. No real deadline expired.", "Resume at the selected step."),
    "injected_execution": ("Controlled execution failure.", "Retry to reuse valid upstream work."),
    "injected": ("Controlled failure injection.", "Retry to reuse completed upstream outputs."),
    "offline": ("Local connection interrupted.", "Start Ollama on loopback and retry."),
    "missing_model": ("Selected model unavailable.", "Check ollama list and the configured model tag."),
    "provider": ("Local inference server error.", "Review Ollama logs before retrying."),
    "restart": ("Backend stopped during execution.", "Check the inference provider and resume this step."),
    "execution": ("The agent returned an execution error.", "Inspect the span inputs and retry the execution."),
    "timeout": ("The agent exceeded its execution deadline.", "Check downstream latency and retry with a bounded workload."),
    "dependency": ("An upstream dependency failed.", "Restore the upstream dependency before retrying."),
    "invalid_output": ("The output failed verification.", "Validate the output schema and retry the agent."),
    "budget": ("A span crossed the workflow cost guardrail.", "Reduce model context and cap output tokens."),
}

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

class Event(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    trace_id: str = Field(min_length=1, max_length=128)
    span_id: str = Field(min_length=1, max_length=128)
    parent_span_id: str | None = Field(default=None, max_length=128)
    workflow_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=128)
    event_type: Literal["start", "finish", "handoff", "retry", "workflow"]
    timestamp: AwareDatetime
    status: Literal["running", "success", "failed", "cancelled"]
    duration_ms: int = Field(default=0, ge=0, le=86400000)
    input_tokens: int = Field(default=0, ge=0, le=1000000000)
    output_tokens: int = Field(default=0, ge=0, le=1000000000)
    estimated_cost: float = Field(default=0, ge=0, le=1000000)
    error_message: str | None = Field(default=None, max_length=2000)
    metadata: dict = Field(default_factory=dict)
    environment: Literal["demo", "local", "external"] = "external"

SCHEMA = """
CREATE TABLE IF NOT EXISTS external_keys (agent_id TEXT PRIMARY KEY, digest TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS fault_plans (trace_id TEXT PRIMARY KEY, config TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS local_runs (
    trace_id TEXT PRIMARY KEY, task TEXT NOT NULL, model TEXT NOT NULL,
    request_id TEXT UNIQUE, reused TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, name TEXT, role TEXT);
CREATE TABLE IF NOT EXISTS workflows (
    id TEXT PRIMARY KEY, label TEXT, scenario TEXT, environment TEXT,
    created_at TEXT, status TEXT, retry_of TEXT, retry_agent TEXT
);
CREATE TABLE IF NOT EXISTS executions (
    trace_id TEXT, span_id TEXT, workflow_id TEXT, parent_span_id TEXT,
    agent_id TEXT, status TEXT, start_at TEXT, end_at TEXT, duration_ms INTEGER,
    input_tokens INTEGER, output_tokens INTEGER, estimated_cost REAL,
    error_message TEXT, input TEXT, output TEXT, environment TEXT,
    PRIMARY KEY (trace_id, span_id)
);
CREATE TABLE IF NOT EXISTS telemetry (
    event_id TEXT PRIMARY KEY, trace_id TEXT, timestamp TEXT, environment TEXT, payload TEXT
);
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY, trace_id TEXT, span_id TEXT, agent_id TEXT, timestamp TEXT,
    category TEXT, severity TEXT, message TEXT, root_cause TEXT, action TEXT,
    status TEXT, environment TEXT
);
CREATE INDEX IF NOT EXISTS execution_environment_time ON executions(environment, start_at);
CREATE INDEX IF NOT EXISTS executions_workflow_time ON executions(workflow_id, start_at);
CREATE INDEX IF NOT EXISTS events_trace_time ON telemetry(trace_id, timestamp);
CREATE INDEX IF NOT EXISTS events_environment_time ON telemetry(environment, timestamp);
CREATE INDEX IF NOT EXISTS incidents_environment_time ON incidents(environment, timestamp);
CREATE INDEX IF NOT EXISTS workflows_environment_time ON workflows(environment, created_at);
"""

from contextvars import ContextVar

sample_db = ContextVar("sample_db", default=None)

@contextmanager
def db():
    default = ".data/gemini.db" if os.getenv("AGENTPULSE_PROVIDER","").strip().lower()=="gemini" else ".data/agentpulse.db"
    path = Path(sample_db.get() or os.environ.get("AGENTPULSE_DB", default))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def initialize():
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        conn.executemany("INSERT OR IGNORE INTO agents VALUES (?,?,?)",
                         [(key, name, role) for key, (name, role) in AGENTS.items()])

def ingest(conn, event):
    payload = event.model_dump(mode="json")
    if event.environment == "local":
        payload["input_tokens"] = event.metadata.get("prompt_eval_count")
        payload["output_tokens"] = event.metadata.get("eval_count")
        if event.metadata.get("duration_unknown"):
            payload["duration_ms"] = None
    if event.environment == "external" and isinstance(event.metadata.get("reported_usage"), list):
        for field in ("input_tokens", "output_tokens"):
            if field not in (event.metadata["reported_usage"] or []):
                payload[field] = None
    ts = event.timestamp.astimezone(timezone.utc).isoformat(timespec="milliseconds")
    payload["timestamp"] = ts
    if not conn.execute("INSERT OR IGNORE INTO telemetry VALUES (?,?,?,?,?)",
                        (event.event_id, event.trace_id, ts, event.environment, json.dumps(payload))).rowcount:
        return None
    conn.execute("INSERT OR IGNORE INTO agents VALUES (?,?,?)",
                 (event.agent_id, str(event.metadata.get("agent_name", event.agent_id)), "External agent"))
    conn.execute("INSERT OR IGNORE INTO workflows VALUES (?,?,?,?,?,?,?,?)",
                 (event.workflow_id, str(event.metadata.get("label", event.workflow_id)), "external",
                  event.environment, ts, "running", None, None))
    if event.event_type == "workflow":
        conn.execute("UPDATE workflows SET status=? WHERE id=?", (event.status, event.workflow_id))
    if event.event_type in ("start", "finish"):
        ended = ts if event.event_type == "finish" else None
        conn.execute("""
            INSERT INTO executions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(trace_id,span_id) DO UPDATE SET
              start_at=min(executions.start_at,excluded.start_at),
              status=CASE WHEN excluded.end_at IS NULL THEN executions.status ELSE excluded.status END,
              end_at=coalesce(excluded.end_at,executions.end_at),
              duration_ms=CASE WHEN excluded.end_at IS NULL THEN executions.duration_ms ELSE excluded.duration_ms END,
              input_tokens=CASE WHEN excluded.end_at IS NULL THEN executions.input_tokens ELSE excluded.input_tokens END,
              output_tokens=CASE WHEN excluded.end_at IS NULL THEN executions.output_tokens ELSE excluded.output_tokens END,
              estimated_cost=CASE WHEN excluded.end_at IS NULL THEN executions.estimated_cost ELSE excluded.estimated_cost END,
              error_message=coalesce(excluded.error_message,executions.error_message),
              input=coalesce(excluded.input,executions.input),output=coalesce(excluded.output,executions.output)
        """, (event.trace_id, event.span_id, event.workflow_id, event.parent_span_id, event.agent_id,
              event.status, ts, ended, event.duration_ms, payload["input_tokens"], payload["output_tokens"],
              event.estimated_cost, event.error_message, json_field(event, "input"), json_field(event, "output"),
              event.environment))
    if event.event_type == "finish" and (event.status == "failed" or event.estimated_cost >= .12):
        category = event.metadata.get("category", "execution") if event.status == "failed" else "budget"
        if not isinstance(category, str) or category not in CAUSES:
            category = "execution"
        cause, action = CAUSES[category]
        if event.environment == "local" and event.metadata.get("provider") == "gemini":
            if category in ("invalid_output", "offline", "provider", "missing_model"):
                cause = event.error_message or "Gemini request failed."
                action = "Check Gemini availability, model and configuration before selective retry."
        elif event.environment == "local" and category == "invalid_output":
            cause, action = "Invalid or incomplete Ollama stream.", "Check model compatibility and retry."
        conn.execute("INSERT OR IGNORE INTO incidents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (f"{event.trace_id}:{event.span_id}:{category}", event.trace_id, event.span_id,
                      event.agent_id, ts, category, "warning" if category == "budget" else "critical",
                      event.error_message or f"Estimated span cost exceeded $0.12 ({event.estimated_cost:.3f}).",
                      cause, action, "open", event.environment))
    return payload

def json_field(event, key):
    return json.dumps(event.metadata[key], ensure_ascii=False) if key in event.metadata else None

def rows(conn, sql, args=()):
    return [dict(row) for row in conn.execute(sql, args)]
