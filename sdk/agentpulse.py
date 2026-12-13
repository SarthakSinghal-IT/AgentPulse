"""AgentPulse external run reporter for Python 3.10+. No dependencies."""
import asyncio
from contextlib import contextmanager
from functools import wraps
from inspect import iscoroutinefunction
import json
import os
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4
import warnings


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _send(run_id, status, **metrics):
    try:
        origin = os.environ["AGENTPULSE_URL"].rstrip("/")
        url = urlsplit(origin)
        if url.path or url.query or url.fragment or url.username or not url.hostname:
            raise ValueError()
        if url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("localhost","127.0.0.1","::1")):
            raise ValueError()
        key = os.environ["AGENTPULSE_AGENT_KEY"]
        data = json.dumps(dict(run_id=run_id,status=status,**metrics)).encode()
        req = Request(origin+"/api/external/runs", data, {
            "Content-Type":"application/json", "Authorization":"Bearer "+key})
        with build_opener(_NoRedirect()).open(req, timeout=5) as result:
            return json.load(result)["trace_id"]
    except Exception:
        warnings.warn("AgentPulse delivery failed. Check URL, key and connectivity.", RuntimeWarning)
        return None


@contextmanager
def track():
    """One external call. Optionally set measured input_tokens/output_tokens on usage."""
    run_id = uuid4().hex
    active = _send(run_id, "running")
    usage = {}
    start = perf_counter()
    try:
        yield usage
    except BaseException as exc:
        if active:
            _send(run_id, "failed", duration_ms=round((perf_counter()-start)*1000), error=type(exc).__name__)
        raise
    else:
        if active:
            counts = {k:v for k,v in usage.items() if k in ("input_tokens","output_tokens") and type(v) is int and v >= 0}
            _send(run_id, "success", duration_ms=round((perf_counter()-start)*1000), **counts)


def monitor(fn):
    """Wrap one ordinary or coroutine function. Arguments and results stay private."""
    if iscoroutinefunction(fn):
        @wraps(fn)
        async def async_wrapper(*args, **kwargs):
            run_id = uuid4().hex
            active = await asyncio.to_thread(_send, run_id, "running")
            start = perf_counter()
            try:
                value = await fn(*args, **kwargs)
            except BaseException as exc:
                if active:
                    await asyncio.to_thread(_send, run_id, "failed",
                        duration_ms=round((perf_counter()-start)*1000), error=type(exc).__name__)
                raise
            if active:
                await asyncio.to_thread(_send, run_id, "success", duration_ms=round((perf_counter()-start)*1000))
            return value
        return async_wrapper

    @wraps(fn)
    def wrapper(*args, **kwargs):
        with track():
            return fn(*args, **kwargs)
    return wrapper
