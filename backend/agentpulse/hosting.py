"""Keep the operator console private and allow the hosted sample workspace."""
import base64
import hashlib
import time
from datetime import datetime

JUDGE_END = datetime.fromisoformat("2026-12-20T18:30:00+05:30").timestamp()
JUDGE_HASH = "0884b3a4c351bad56defb0d36cd72de0ef43bda6ffa9f9ba7c984ca7490808f5"

import os
import re
import secrets

from starlette.requests import HTTPConnection
from starlette.responses import PlainTextResponse


def hosted():
    return os.getenv("RENDER") == "true" or os.getenv("AGENTPULSE_HOSTED") == "1"


class HostedAccess:
    def __init__(self, app):
        self.app = app
        self.host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").lower()
        password = os.getenv("AGENTPULSE_PASSWORD", "")
        if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", self.host):
            raise RuntimeError("Hosted mode requires RENDER_EXTERNAL_HOSTNAME.")
        if len(password) < 16 or not password.isascii() or not password.isprintable():
            raise RuntimeError("Set AGENTPULSE_PASSWORD to at least 16 printable ASCII characters.")
        self.auth = b"Basic " + base64.b64encode(("agentpulse:" + password).encode())
        # Browser WebSocket clients cannot set Authorization. Issue a random
        # session-only credential after Basic auth and invalidate it on restart.
        self.judge_ticket = secrets.token_urlsafe(32)
        self.ticket = secrets.token_urlsafe(32)

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        ws = scope["type"] == "websocket"
        if not ws and scope["method"] in ("GET", "HEAD") and scope["path"] == "/healthz":
            return await self.app(scope, receive, send)
        conn = HTTPConnection(scope)
        headers = conn.headers
        origins = headers.getlist("origin")
        host_ok = headers.getlist("host") == [self.host]
        origin_ok = origins == ["https://" + self.host]
        basic = secrets.compare_digest(headers.get("authorization", "").encode(), self.auth)
        if scope["path"].startswith("/judge/"):
            enabled = time.time() < JUDGE_END and os.getenv("AGENTPULSE_DISABLE_JUDGE") != "1"
            credential = hashlib.sha256(headers.get("authorization","").encode()).hexdigest()
            judge = secrets.compare_digest(credential, JUDGE_HASH)
            if ws:
                cookie = conn.cookies.get("__Host-ap-judge","")
                if not (enabled and host_ok and origin_ok and secrets.compare_digest(cookie.encode(),self.judge_ticket.encode())):
                    return await send({"type":"websocket.close","code":1008})
                return await self.app(scope,receive,send)
            if not enabled or not host_ok or (origins and not origin_ok) or (
                    scope["method"] not in ("GET","HEAD") and not origin_ok):
                return await PlainTextResponse("Judge access unavailable",403)(scope,receive,send)
            ticket = conn.cookies.get("__Host-ap-judge","")
            if not judge and not secrets.compare_digest(ticket.encode(),self.judge_ticket.encode()):
                return await PlainTextResponse("Judge login required",401,headers={
                    "WWW-Authenticate":'Basic realm="AgentPulse judges"', "Cache-Control":"no-store"
                })(scope,receive,send)

            async def private(message):
                if message["type"]=="http.response.start":
                    from starlette.datastructures import MutableHeaders
                    out=MutableHeaders(scope=message)
                    out["Cache-Control"]="private, no-store"
                    out["X-Frame-Options"]="DENY"
                    out["Referrer-Policy"]="same-origin"
                    if scope["path"]=="/judge/":
                        out.append("Set-Cookie",f"__Host-ap-judge={self.judge_ticket}; Path=/; Secure; HttpOnly; SameSite=Strict")
                await send(message)
            return await self.app(scope,receive,private)
        if scope["path"].startswith("/sample/") and host_ok and (
            (ws and origin_ok) or (not ws and (not origins or origin_ok)
            and (scope["method"] in ("GET","HEAD") or headers.get("sec-fetch-site") != "cross-site"))
        ):
            return await self.app(scope, receive, send)
        if ws:
            cookie = conn.cookies.get("__Host-ap-ws", "")
            if not host_ok or not origin_ok or not (basic or secrets.compare_digest(cookie.encode(), self.ticket.encode())):
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)
        if not host_ok or (origins and not origin_ok) or headers.get("sec-fetch-site") == "cross-site" and scope["method"] not in ("GET","HEAD"):
            return await PlainTextResponse("Forbidden", 403)(scope, receive, send)
        path = scope["path"]
        public = scope["method"] in ("GET", "HEAD") and (
            path in ("/", "/index.html", "/api/runtime") or
            re.fullmatch(r"/assets/[a-zA-Z0-9_.-]+\.(?:js|css)", path)
        )
        # The dedicated ingestion route validates its own scoped Bearer key.
        agent_post = path == "/api/external/runs" and scope["method"] == "POST"
        if not public and not basic and not agent_post:
            return await PlainTextResponse("Authentication required", 401, headers={
                "WWW-Authenticate": 'Basic realm="AgentPulse"', "Cache-Control": "no-store"
            })(scope, receive, send)

        async def secure(message):
            if message["type"] == "http.response.start":
                from starlette.datastructures import MutableHeaders
                out = MutableHeaders(scope=message)
                out["Cache-Control"] = "private, no-store"
                out["X-Content-Type-Options"] = "nosniff"
                out["X-Frame-Options"] = "DENY"
                out["Referrer-Policy"] = "same-origin"
                if basic and path in ("/console", "/api/runtime"):
                    out.append("Set-Cookie", f"__Host-ap-ws={self.ticket}; Path=/; Secure; HttpOnly; SameSite=Strict")
            await send(message)
        await self.app(scope, receive, secure)
