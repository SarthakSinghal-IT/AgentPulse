"""Per-agent write-only telemetry. The sender retains execution control."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import secrets
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .store import Event, db, ingest, rows


class Registration(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class Run(BaseModel, extra="forbid"):
    run_id: UUID
    status: Literal["running", "success", "failed"]
    duration_ms: int | None = Field(default=None, ge=0, le=86400000)
    input_tokens: int | None = Field(default=None, ge=0, le=10**9)
    output_tokens: int | None = Field(default=None, ge=0, le=10**9)
    error: str | None = Field(default=None, max_length=300)


def digest(key):
    return sha256(key.encode()).hexdigest()


def routes(publish):
    router = APIRouter(prefix="/api/external")

    @router.get("/sdk")
    def sdk():
        return FileResponse(Path(__file__).resolve().parents[2]/"sdk"/"agentpulse.py",
                            filename="agentpulse.py", media_type="text/plain")

    @router.get("/agents")
    def agents(response: Response):
        response.headers["Cache-Control"] = "no-store"
        with db() as conn:
            return rows(conn, """SELECT a.id,a.name,k.digest IS NULL AS revoked,
                count(e.span_id) AS runs,max(coalesce(e.end_at,e.start_at)) AS last_seen
                FROM external_keys k JOIN agents a ON k.agent_id=a.id
                LEFT JOIN executions e ON e.agent_id=a.id AND e.environment='external'
                GROUP BY a.id ORDER BY k.rowid DESC""")

    @router.post("/agents", status_code=201)
    def register(body: Registration, response: Response):
        name = body.name.strip()
        if not name or not name.isprintable():
            raise HTTPException(422, "Enter a printable agent name.")
        agent = "ext-"+uuid4().hex
        key = "ap_"+secrets.token_urlsafe(32)
        with db() as conn:
            conn.execute("INSERT INTO agents VALUES (?,?,?)", (agent,name,"External agent"))
            conn.execute("INSERT INTO external_keys VALUES (?,?)", (agent,digest(key)))
        response.headers["Cache-Control"] = "no-store"
        return {"id":agent,"key":key}

    @router.post("/agents/{agent}/revoke")
    def revoke(agent: str):
        with db() as conn:
            if not conn.execute("UPDATE external_keys SET digest=NULL WHERE agent_id=?", (agent,)).rowcount:
                raise HTTPException(404, "Unknown agent.")
        return {"revoked":True}

    @router.post("/runs", status_code=202)
    async def report(body: Run, authorization: str = Header(default="")):
        key = authorization.removeprefix("Bearer ")
        if key == authorization or not key.startswith("ap_"):
            raise HTTPException(401, "Agent key required.")
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT agent_id,name FROM external_keys JOIN agents ON id=agent_id WHERE digest=?",
                               (digest(key),)).fetchone()
            if not row:
                raise HTTPException(401, "Invalid or revoked agent key.")
            agent = row["agent_id"]
            trace = agent+"-"+body.run_id.hex
            previous = conn.execute("SELECT status FROM workflows WHERE id=?", (trace,)).fetchone()
            start = body.status == "running"
            if previous and previous["status"] != "running" and not start and previous["status"] != body.status:
                raise HTTPException(409, "Run already ended.")
            if previous and (start or previous["status"] != "running"):
                return {"trace_id":trace,"accepted":False}
            if not start and (not previous or body.duration_ms is None):
                raise HTTPException(409, "Send start first and include measured duration on completion.")
            def record(kind):
                return ingest(conn, Event(event_id=trace+"-"+kind, trace_id=trace, workflow_id=trace,
                    span_id=trace, agent_id=agent, event_type=kind, status=body.status,
                    timestamp=datetime.now(timezone.utc), duration_ms=body.duration_ms or 0,
                    input_tokens=body.input_tokens or 0, output_tokens=body.output_tokens or 0,
                    error_message=body.error if body.status=="failed" else None,
                    metadata={"label":row["name"],"agent_name":row["name"],
                              "reported_usage":[k for k in ("input_tokens","output_tokens") if getattr(body,k) is not None]}))
            messages = [record("start")] if start else [record("finish"),record("workflow")]
        for event in messages:
            if event:
                await publish(event)
        return {"trace_id":trace,"accepted":True}

    return router
