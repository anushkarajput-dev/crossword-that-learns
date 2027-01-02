"""The extra test must replay the official games exactly, and swap nothing but the model."""
import io
import json
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine import player, verify
from engine.benchmark import OtherPlayer, clashes, games_of, learned_from, report
from engine.gemini import GeminiError
from engine.other_models import Cerebras, Claude

ROOT = Path(__file__).resolve().parents[1]


def test_learning_again_from_the_official_games_gives_the_official_weights():
    policy, untrained, learned, count = learned_from(games_of(ROOT, player.MODEL))
    official = json.loads((ROOT / "runs/policies/policy_v5.json").read_text())["weights"]
    assert policy.weights == pytest.approx(official) and count > 80 and untrained > 0 and learned > 0
    assert player.MODEL in report(ROOT)


def test_only_the_model_name_changes():
    class Spy:
        def ask(self, *args):
            return args
    assert OtherPlayer(Spy(), "other").ask("official", "s", "p", str, "low", "t") == ("other", "s", "p", str, "low", "t")


def test_guesses_that_clash_with_the_board_are_counted():
    assert clashes(ROOT, player.MODEL) == set()
    assert clashes(ROOT, "claude-haiku-5-5") == {("round-2", "current_affairs_fan", "4D"), ("round-4", "entertainment_fan", "4D")}
    assert "claude-haiku-5-5, 2 (-23% without)" in report(ROOT)


def test_the_official_results_check_out(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    verify.main()
    assert "v5 reproduced" in capsys.readouterr().out


PROMPT = "STORIES YOU READ\n\nlong news\n\nTHE BOARD: clues you have not tried yet\n\n1A (3 letters) ...  A clue"


def test_claude_gets_the_same_words_and_answers_are_saved(tmp_path):
    asked = []

    class FakeMessages:
        def parse(self, **request):
            asked.append(request)
            usage = SimpleNamespace(input_tokens=100, cache_creation_input_tokens=20_000, cache_read_input_tokens=0, output_tokens=50)
            return SimpleNamespace(stop_reason="end_turn", usage=usage, parsed_output=player.Turn(clue_id="1A", guess="GOA"))

    claude = Claude(tmp_path, client=SimpleNamespace(messages=FakeMessages()))
    for _ in range(2):
        assert claude.ask("claude-haiku-5-5", "s", PROMPT, player.Turn, "low", "t").guess == "GOA"
    assert len(asked) == 1 and "".join(part["text"] for part in asked[0]["messages"][0]["content"]) == PROMPT
    assert claude.spent == pytest.approx((100 * 0.10 + 20_000 * 0.125 + 50 * 0.50) / 1e6)


def test_qwen_answers_are_read_and_an_empty_credit_is_clear(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("CEREBRAS_API_KEY=SECRET\n")
    qwen = Cerebras(tmp_path)
    reply = {"choices": [{"message": {"content": '{"clue_id": "1A", "guess": "GOA"}'}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: io.BytesIO(json.dumps(reply).encode()))
    assert qwen.ask("qwen-3.8-27b", "s", PROMPT, player.Turn, "low").guess == "GOA"

    def refuse(request, timeout):
        raise urllib.error.HTTPError("u", 402, "x", {}, io.BytesIO(b"no credit for SECRET"))
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(GeminiError, match="used up") as caught:
        qwen.ask("qwen-3.8-27b", "s", PROMPT, player.Turn, "low", "again")
    assert "SECRET" not in str(caught.value)


def test_a_missing_key_says_what_to_do(tmp_path):
    (tmp_path / ".env").write_text("CEREBRAS_API_KEY=\n")
    with pytest.raises(GeminiError, match="CEREBRAS_API_KEY"):
        Cerebras(tmp_path)
