"""The only file that talks to an AI model: Google's Gemini, over plain HTTPS.

Every answer is saved in runs/private/calls/, so a run that stops (a daily limit, a lost
connection) carries on from where it was and never pays for the same question twice.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
CALLS = Path("runs/private/calls")
# Free-plan limits per minute: requests, input tokens.
LIMITS = {"gemini-3.5-flash-lite": (15, 250_000), "gemini-3.1-flash-lite": (15, 250_000)}
DEFAULT_LIMIT = (5, 250_000)
Shape = TypeVar("Shape", bound=BaseModel)


class GeminiError(Exception):
    pass


class DailyLimit(GeminiError):
    """The free plan's requests for today are used up. Run the same command again after the reset."""


class Client(Protocol):
    def ask(self, model: str, system: str, prompt: str, shape: type[Shape], thinking: str, tag: str = "") -> Shape: ...


def plain_schema(shape: type[BaseModel]) -> dict:
    """The JSON schema with every reference written out and the decoration removed."""
    schema = shape.model_json_schema()
    definitions = schema.pop("$defs", {})

    def expand(node):
        if isinstance(node, list):
            return [expand(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return expand(definitions[node["$ref"].rsplit("/", 1)[1]])
        return {k: ({name: expand(v) for name, v in value.items()} if k == "properties" else expand(value))
                for k, value in node.items() if k not in ("title", "default")}

    return expand(schema)


def output_text(reply: dict) -> str:
    return "".join(
        part.get("text", "")
        for step in reply.get("steps", []) if step.get("type") == "model_output"
        for part in step.get("content", []) if part.get("type") == "text"
    )


def read_key(root: Path) -> str:
    key = os.environ.get("GEMINI_API_KEY", "")
    env = root / ".env"
    if not key and env.exists():
        found = re.findall(r"^GEMINI_API_KEY=(.+)$", env.read_text(encoding="utf-8"), re.M)
        key = found[-1].strip().strip("'\"") if found else ""
    if not key:
        raise GeminiError("no Gemini key: put GEMINI_API_KEY=... in the .env file")
    return key


class Gemini:
    def __init__(self, root: Path = Path(".")) -> None:
        self._key = read_key(root)
        self._folder = root / CALLS
        self._recent: dict[str, deque] = defaultdict(deque)
        self.requests = 0  # sent in this run, not counting saved answers

    def ask(self, model: str, system: str, prompt: str, shape: type[Shape], thinking: str, tag: str = "") -> Shape:
        """`tag` separates repeat plays of the same puzzle. It is never sent to the model."""
        body = {
            "model": model, "input": prompt, "system_instruction": system, "store": False,
            "generation_config": {"thinking_level": thinking},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": plain_schema(shape)},
        }
        name = hashlib.sha256(json.dumps([body, tag], sort_keys=True).encode("utf-8")).hexdigest()
        path = self._folder / f"{name}.json"
        if path.exists():
            return shape.model_validate(json.loads(path.read_text(encoding="utf-8"))["answer"])
        problem = ""
        for _ in range(3):
            self._wait(model, (len(prompt) + len(system)) // 3)
            reply = self._post(body)
            try:
                answer = shape.model_validate_json(output_text(reply))
            except ValidationError as error:
                problem = f"status {reply.get('status')}, {error.error_count()} problems in the answer"
                continue
            self._folder.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps({
                "model": model, "tag": tag, "usage": reply.get("usage"), "answer": answer.model_dump(),
            }, ensure_ascii=False, indent=1), encoding="utf-8")
            temporary.replace(path)
            return answer
        raise GeminiError(f"{model} gave no usable answer after 3 tries: {problem}")

    def _wait(self, model: str, tokens: int) -> None:
        """Stay under the per-minute limits instead of running into them."""
        per_minute, token_limit = LIMITS.get(model, DEFAULT_LIMIT)
        recent = self._recent[model]
        while True:
            now = time.monotonic()
            while recent and now - recent[0][0] > 61:
                recent.popleft()
            if not recent or (len(recent) < per_minute and sum(t for _, t in recent) + tokens <= token_limit * 0.9):
                recent.append((now, tokens))
                return
            time.sleep(max(0.2, 61 - (now - recent[0][0])))

    def _post(self, body: dict) -> dict:
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._key, "Api-Revision": "2026-05-20"}
        for attempt in range(6):
            try:
                with urllib.request.urlopen(urllib.request.Request(ENDPOINT, data=data, headers=headers), timeout=180) as response:
                    self.requests += 1
                    return json.load(response)
            except urllib.error.HTTPError as error:
                detail = self._detail(error)
                if error.code == 429 and ("quota_exceeded" in detail or "per day" in detail):
                    raise DailyLimit(f"{body['model']}: today's free requests are used up. Run the same command again after about 1:30 pm India time; finished work is saved.") from None
                if error.code not in (408, 429, 500, 502, 503, 504) or attempt == 5:
                    raise GeminiError(f"Gemini answered {error.code}: {detail}") from None
                reason = str(error.code)
            except (http.client.HTTPException, OSError) as error:  # includes timeouts and broken connections
                if attempt == 5:
                    raise GeminiError(f"could not reach Gemini: {error}") from None
                reason = str(error)
            print(f"   {body['model']} is busy ({reason}), trying again", file=sys.stderr, flush=True)
            time.sleep(min(60, 4 * 2 ** attempt))
        raise AssertionError("unreachable")

    def _detail(self, error: urllib.error.HTTPError) -> str:
        try:
            found = json.load(error).get("error", {})
            text = f"{found.get('code')} {found.get('message')}"
        except (ValueError, AttributeError):
            text = "no details"
        return text.replace(self._key, "***")[:400]
