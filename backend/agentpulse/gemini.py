"""Gemini Developer API. One bounded async SSE request per agent, no SDK or retries."""
import asyncio
import json
import os
import re
from time import perf_counter

import httpx

from .answers import ANSWER, answer
from .ollama import InferenceError


def invalid():
    return InferenceError("invalid_output", "Gemini returned an invalid or incomplete structured response.")


def failure(code):
    if code in (401, 403):
        return InferenceError("credentials", "Gemini rejected access. Check the server credentials and project.")
    if code == 404:
        return InferenceError("missing_model", "The configured Gemini model is unavailable.")
    if code == 429:
        return InferenceError("rate_limit", "Gemini quota reached. Wait for quota to reset before retrying.")
    if code in (408, 504):
        return InferenceError("timeout", "Gemini exceeded the request timeout.")
    if code == 400:
        return InferenceError("provider", "Gemini rejected the request. Check the model, credentials and schema.")
    return InferenceError("provider", "Gemini request failed. Check service availability before retrying.")


async def frames(response):
    lines = []
    size = 0
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            size += len(line)
            if size > 1_048_576:
                raise invalid()
            lines.append(line[5:].lstrip())
        elif not line and lines:
            yield json.loads("\n".join(lines))
            lines.clear()
    if lines:
        yield json.loads("\n".join(lines))


def usage(stats, data):
    # Gemini sends cumulative snapshots. Never sum chunks or infer missing counts.
    if not isinstance(data, dict):
        raise invalid()
    for field, target in (("promptTokenCount", "prompt_eval_count"),
                          ("candidatesTokenCount", "candidate_tokens"),
                          ("thoughtsTokenCount", "thoughts_tokens"),
                          ("totalTokenCount", "total_tokens"),
                          ("cachedContentTokenCount", "cached_tokens")):
        if field in data:
            n = data[field]
            if type(n) is not int or not 0 <= n <= 10**9:
                raise invalid()
            stats[target] = n
    if "candidate_tokens" in stats:
        output = stats["candidate_tokens"] + stats.get("thoughts_tokens", 0)
        if output > 10**9:
            raise invalid()
        stats["eval_count"] = output


class Gemini:
    provider = "gemini"

    def __init__(self, transport=None):
        self.model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip()
        if not re.fullmatch(r"gemini-[a-zA-Z0-9._-]{1,100}", self.model):
            raise RuntimeError("Set GEMINI_MODEL to a Gemini model ID without a path.")
        self.timeout = min(3600, max(1, float(os.getenv("AGENTPULSE_TIMEOUT", "120"))))
        self.limit = max(32, min(2048, int(os.getenv("AGENTPULSE_MAX_TOKENS", "512"))))
        self.transport = transport

    async def check(self):
        # The UI polls this frequently. Check configuration without consuming quota.
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise InferenceError("credentials", "Configure GEMINI_API_KEY on the server.")

    async def chat(self, system, payload, on_text, *, schema=None):
        await self.check()
        config = {"responseMimeType": "application/json", "responseJsonSchema": schema or ANSWER,
                  "maxOutputTokens": self.limit}
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": json.dumps(payload, ensure_ascii=False)}]}],
                "generationConfig": config}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:streamGenerateContent?alt=sse"
        headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"].strip(), "accept": "text/event-stream"}
        stats = {"limit": self.limit, "provider": self.provider}
        start = perf_counter()
        text = sent = ""
        reason = None
        try:
            async with asyncio.timeout(self.timeout), httpx.AsyncClient(
                timeout=self.timeout, transport=self.transport, trust_env=False, follow_redirects=False
            ) as client:
                async with client.stream("POST", url, headers=headers, json=body) as response:
                    if response.status_code != 200:
                        raise failure(response.status_code)
                    async for frame in frames(response):
                        if not isinstance(frame, dict):
                            raise invalid()
                        usage(stats, frame.get("usageMetadata", {}))
                        if "error" in frame:
                            raise failure(frame["error"].get("code"))
                        if frame.get("promptFeedback", {}).get("blockReason"):
                            raise InferenceError("blocked", "Gemini blocked the prompt. Review the task.")
                        candidates = frame.get("candidates", [])
                        if not candidates and "usageMetadata" in frame:
                            continue
                        if not isinstance(candidates, list) or len(candidates) != 1 or reason:
                            raise invalid()
                        candidate = candidates[0]
                        reason = candidate.get("finishReason")
                        for part in candidate.get("content", {}).get("parts", []):
                            if part.get("thought"):
                                continue
                            piece = part.get("text", "")
                            if not isinstance(piece, str):
                                raise invalid()
                            if piece:
                                if not text:
                                    stats["ttft_ms"] = round((perf_counter()-start)*1000)
                                text += piece
                                if len(text) > 32768:
                                    raise invalid()
                        if reason == "MAX_TOKENS":
                            stats["stop_reason"] = "max_tokens"
                            raise InferenceError("truncated", "Gemini reached the output limit. Output withheld.")
                        if reason and reason != "STOP":
                            raise InferenceError("blocked", "Gemini stopped generation without a usable answer.")
                        if not schema and not reason:
                            preview = answer(text)
                            if preview and preview != sent:
                                preview.encode("utf-8")
                                await on_text(preview)
                                sent = preview
            if reason != "STOP":
                raise invalid()
            stats["stop_reason"] = "stop"
            obj = json.loads(text)
            if schema:
                if (not isinstance(obj, dict) or set(obj) != {"focus"} or
                        obj["focus"] not in schema["properties"]["focus"]["enum"]):
                    raise invalid()
                return text, stats
            blocks = obj.get("answer")
            if not isinstance(blocks, list) or not 1 <= len(blocks) <= 12:
                raise invalid()
            result = answer(text, final=True)
            if not result:
                raise invalid()
            result.encode("utf-8")
            if result != sent:
                await on_text(result)
            return result, stats
        except InferenceError as exc:
            error = exc
        except (TimeoutError, httpx.TimeoutException):
            error = failure(408)
        except httpx.HTTPError:
            error = InferenceError("offline", "Could not reach Gemini. Check connectivity and retry.")
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            error = invalid()
        # Never persist provider bodies, request headers or raw exception strings.
        error.stats = stats
        raise error from None
