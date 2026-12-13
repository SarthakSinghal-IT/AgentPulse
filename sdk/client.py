"""Dependency-free telemetry transport for AgentPulse."""
import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from uuid import uuid4


class Client:
    def __init__(self, base_url="http://127.0.0.1:8000", timeout=5):
        self.endpoint = base_url.rstrip("/") + "/api/telemetry"
        self.timeout = timeout

    @staticmethod
    def event(*, trace_id, span_id, workflow_id, agent_id, event_type, status, **fields):
        return {
            "event_id": uuid4().hex,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "trace_id": trace_id,
            "span_id": span_id,
            "workflow_id": workflow_id,
            "agent_id": agent_id,
            "event_type": event_type,
            "status": status,
            **fields,
        }

    def send(self, event):
        """Resend the same event object after transport errors to keep its event ID."""
        request = Request(self.endpoint, json.dumps(event).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=self.timeout) as response:
            return json.load(response)["accepted"]
