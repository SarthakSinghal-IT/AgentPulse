"""One loopback-only, cancellable Ollama chat stream per invocation."""
import asyncio
import json
import os
from time import perf_counter

import httpx

from .answers import ANSWER, answer


class InferenceError(Exception):
    def __init__(self, category, message):
        super().__init__(message)
        self.category = category


def invalid():
    return InferenceError("invalid_output", "Ollama returned malformed or incomplete output.")


def classify(exc):
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return InferenceError("timeout", "Ollama exceeded the request timeout.")
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code == 404:
            return InferenceError("missing_model", "Ollama could not find the selected model.")
        return InferenceError("provider", f"Ollama returned HTTP {exc.response.status_code}.")
    if isinstance(exc, httpx.HTTPError):
        return InferenceError("offline", "Ollama connection unavailable or interrupted.")
    return invalid()


def metrics(frame):
    result = {}
    for key in ("prompt_eval_count", "eval_count", "load_duration", "eval_duration", "total_duration"):
        if key in frame:
            n = frame[key]
            if type(n) is not int or not 0 <= n < 2**63 or (key.endswith("count") and n > 10**9):
                raise invalid()
            result[key] = n
    if result.get("eval_duration") and "eval_count" in result:
        result["tokens_per_second"] = round(result["eval_count"] * 1e9 / result["eval_duration"], 2)
    return result


class Ollama:
    provider = "ollama"

    def __init__(self, transport=None):
        self.model = os.getenv("AGENTPULSE_MODEL", "qwen3:4b").strip()
        self.timeout = min(3600, max(1, float(os.getenv("AGENTPULSE_TIMEOUT", "120"))))
        self.limit = max(32, min(2048, int(os.getenv("AGENTPULSE_MAX_TOKENS", "512"))))
        self.transport = transport

    def client(self):
        return httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False,
                                 timeout=self.timeout, transport=self.transport)

    async def check(self):
        try:
            async with asyncio.timeout(4), self.client() as client:
                response = await client.get("/api/tags")
                models = response.raise_for_status().json()["models"]
                if not isinstance(models, list):
                    raise invalid()
                for item in models:
                    if (item.get("name") == self.model and not item.get("remote_model")
                            and not item.get("remote_host") and "cloud" not in self.model.lower()):
                        return
                raise InferenceError("missing_model", "Configured local model is not installed.")
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise classify(exc) from exc

    async def chat(self, system, payload, on_text, *, schema=None):
        body = {"model": self.model, "stream": True, "keep_alive": "5m",
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                "options": {"num_ctx": 4096, "num_predict": self.limit, "temperature": .2}}
        if self.model.lower().startswith(("qwen3", "deepseek-r1")):
            body["think"] = False
        if self.model.lower().startswith("qwen3"):
            body["messages"][0]["content"] += " Return only the requested JSON. /no_think"
        body["format"] = schema or ANSWER
        start = perf_counter()
        first = None
        text = ""
        sent = ""
        try:
            async with asyncio.timeout(self.timeout), self.client() as client:
                async with client.stream("POST", "/api/chat", json=body) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        frame = json.loads(line)
                        if not isinstance(frame, dict):
                            raise invalid()
                        if frame.get("error"):
                            raise InferenceError("provider", "Ollama reported a stream error.")
                        piece = frame.get("message", {}).get("content", "")
                        if not isinstance(piece, str) or type(frame.get("done")) is not bool:
                            raise invalid()
                        if piece:
                            if first is None:
                                first = round((perf_counter()-start)*1000)
                            text += piece
                            if len(text) > 32768:
                                raise invalid()
                        done = frame["done"]
                        reason = frame.get("done_reason")
                        if reason is not None and not isinstance(reason, str):
                            raise invalid()
                        result = text if schema else answer(text, final=done)
                        if done:
                            stats = metrics(frame)
                            truncated = reason in ("length", "max_tokens", "limit") or (
                                reason is None and stats.get("eval_count", 0) >= self.limit)
                            if truncated or (reason not in (None, "stop")) or not result.strip():
                                exc = InferenceError("truncated", "Incomplete output. Generation limit reached.") if truncated else invalid()
                                exc.stats = dict(stats, stop_reason=reason, limit=self.limit)
                                raise exc
                        if result and result != sent and not schema:
                            await on_text(result)
                            sent = result
                        if done:
                            return result, {**stats, "ttft_ms": first, "stop_reason": reason, "limit": self.limit}
            raise invalid()
        except (httpx.HTTPError, TimeoutError, ValueError, TypeError, AttributeError) as exc:
            raise classify(exc) from exc
