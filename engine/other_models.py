"""Other companies' models, used only by the extra test in engine/benchmark.py.

They answer the same `ask` call as engine/gemini.py and save every answer in the same place,
so a run that stops carries on without paying for the same guess twice.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from pydantic import ValidationError

from engine.gemini import CALLS, Client, Gemini, GeminiError, plain_schema

# US dollars per million tokens: fresh input, input saved for reuse, reused input, output. Read from the price pages on 2 January 2027.
PRICES = {"claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50), "qwen-3.8-27b": (0.99, 0.99, 0.99, 1.49)}


def read_named_key(root: Path, name: str) -> str:
    found = re.findall(rf"^{name}=(.+)$", (root / ".env").read_text(encoding="utf-8"), re.M) if (root / ".env").exists() else []
    key = os.environ.get(name, "") or (found[-1].strip().strip("'\"") if found else "")
    if not key:
        raise GeminiError(f"no key: put {name}=... in the .env file")
    return key


class Saved:
    """Asks once, checks the shape of the answer, saves it, and adds up the cost."""

    def __init__(self, root: Path = Path(".")) -> None:
        self._folder, self.spent, self.requests = root / CALLS, 0.0, 0

    def ask(self, model, system, prompt, shape, thinking, tag=""):
        question = [type(self).__name__, model, system, prompt, plain_schema(shape), thinking, tag]
        path = self._folder / (hashlib.sha256(json.dumps(question, sort_keys=True).encode("utf-8")).hexdigest() + ".json")
        if path.exists():
            return shape.model_validate(json.loads(path.read_text(encoding="utf-8"))["answer"])
        for _ in range(3):
            answer, tokens = self._answer(model, system, prompt, shape, thinking)
            self.requests += 1
            self.spent += sum(n * price for n, price in zip(tokens, PRICES[model])) / 1e6
            if answer is not None:
                self._folder.mkdir(parents=True, exist_ok=True)
                saved = {"model": model, "tag": tag, "usage": dict(zip(("fresh", "stored", "reused", "output"), tokens)), "answer": answer.model_dump()}
                path.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
                return answer
        raise GeminiError(f"{model} gave no usable answer after 3 tries")


def news_and_board(prompt: str) -> tuple[str, str]:
    """The news stays the same for a whole game; only the board changes. Joined, they are the prompt unchanged."""
    cut = prompt.rfind("THE BOARD:")
    return (prompt[:cut], prompt[cut:]) if cut > 0 else ("", prompt)


class Claude(Saved):
    def __init__(self, root: Path = Path("."), client=None) -> None:
        super().__init__(root)
        if client is None:
            import anthropic  # only needed here: uv run --with anthropic ...
            client = anthropic.Anthropic(api_key=read_named_key(root, "CLAUDE_API_KEY"), max_retries=6)
        self._client = client

    def _answer(self, model, system, prompt, shape, thinking):
        news, board = news_and_board(prompt)
        content = [{"type": "text", "text": news, "cache_control": {"type": "ephemeral"}}] if news else []
        try:
            reply = self._client.messages.parse(
                model=model, max_tokens=4000, system=system, output_format=shape, output_config={"effort": thinking},
                messages=[{"role": "user", "content": [*content, {"type": "text", "text": board}]}])
        except ValidationError:
            return None, (0, 0, 0, 0)  # cut off in the middle of its answer
        used = reply.usage
        tokens = (used.input_tokens, used.cache_creation_input_tokens or 0, used.cache_read_input_tokens or 0, used.output_tokens)
        return (reply.parsed_output if reply.stop_reason == "end_turn" else None), tokens


class Cerebras(Saved):
    """Runs Qwen. Its free credit allows 150,000 new input tokens a minute, so requests are spaced out."""

    ENDPOINT = "https://api.cerebras.ai/v1/chat/completions"
    PER_MINUTE = 130_000

    def __init__(self, root: Path = Path(".")) -> None:
        super().__init__(root)
        self._key, self._free_at = read_named_key(root, "CEREBRAS_API_KEY"), 0.0

    def _answer(self, model, system, prompt, shape, thinking):
        reply = self._post({
            "model": model, "reasoning_effort": thinking, "max_completion_tokens": 8000,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "turn", "strict": True, "schema": {**plain_schema(shape), "additionalProperties": False}}},
        })
        used = reply.get("usage", {})
        self._free_at = time.monotonic() + 60 * used.get("prompt_tokens", 0) / self.PER_MINUTE
        try:
            answer = shape.model_validate_json(reply["choices"][0]["message"].get("content") or "")
        except ValidationError:
            answer = None
        return answer, (used.get("prompt_tokens", 0), 0, 0, used.get("completion_tokens", 0))

    def _post(self, body: dict) -> dict:
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}", "User-Agent": "python-client/1.0"}
        for attempt in range(6):
            time.sleep(max(0.0, self._free_at - time.monotonic()))
            try:
                with urllib.request.urlopen(urllib.request.Request(self.ENDPOINT, json.dumps(body).encode("utf-8"), headers), timeout=120) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace").replace(self._key, "***")[:300]
                if error.code == 402:
                    raise GeminiError(f"Cerebras: the free credit is used up. {detail}") from None
                if error.code not in (408, 429, 500, 502, 503, 504) or attempt == 5:
                    raise GeminiError(f"Cerebras answered {error.code}: {detail}") from None
            except OSError as error:
                if attempt == 5:
                    raise GeminiError(f"could not reach Cerebras: {error}") from None
            time.sleep(10 * (attempt + 1))
        raise AssertionError("unreachable")


def client_for(model: str, root: Path = Path(".")) -> Client:
    return Claude(root) if model.startswith("claude-") else Cerebras(root) if model.startswith("qwen") else Gemini(root)
