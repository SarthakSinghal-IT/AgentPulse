"""Parse only the answer channel. Never expose an ambiguous untagged prefix live."""
import json
import re

TAG = re.compile(r"<\s*(/?)\s*(?:think(?:ing)?|analysis|reasoning)\s*>", re.I)
THOUGHT = re.compile(r"^\s*(?:okay[, .]+|let me (?:think|analyze)|the user (?:wants|asked)|we need to |(?:thinking|analysis)[:\n])", re.I)
ANSWER = {"type": "object", "properties": {"answer": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 12}},
          "required": ["answer"], "additionalProperties": False}


def visible(raw):
    """Return visible segments and whether a reasoning region is still open."""
    parts = []
    depth = offset = 0
    for match in TAG.finditer(raw):
        if match[1]:
            if not depth:
                # Some templates prefill the opener outside message.content.
                parts.clear()
            depth = max(0, depth-1)
        else:
            if not depth:
                parts.append(raw[offset:match.start()])
            depth += 1
        offset = match.end()
    if not depth:
        parts.append(raw[offset:])
    return "".join(parts).strip(), bool(depth)


def answer(raw, final=False):
    clean, opened = (raw.strip(), False) if raw.lstrip().startswith("{") else visible(raw)
    if opened:
        return ""
    if clean.startswith("{"):
        try:
            value = json.loads(clean)
        except ValueError:
            # Release only whole JSON strings. An incomplete string could still
            # contain an orphan closing tag that invalidates its entire prefix.
            if final or not clean.endswith(('"', ',')):
                return ""
            try:
                value = json.loads(clean.rstrip(',')+']}')
            except ValueError:
                return ""
        if not isinstance(value, dict) or set(value) != {"answer"}:
            return ""
        blocks = value["answer"]
        if isinstance(blocks, str):
            blocks = [blocks]
        if not isinstance(blocks, list) or not all(isinstance(block, str) for block in blocks):
            return ""
        clean, opened = visible("\n".join(blocks))
        if opened:
            return ""
    elif not final:
        return ""
    if THOUGHT.match(clean) or re.search(r"<\s*/?\s*(?:th(?:i(?:n[k]?)?)?|think(?:ing)?|analysis|reasoning)\s*$", clean, re.I):
        return ""
    return clean.strip()
