"""The whole engine with a made-up model and made-up news. No requests are sent."""
import hashlib
import io
import json
import random
import re
import shutil
import urllib.error
from datetime import date, timedelta

import pytest

from engine import gemini
from engine.creator import CHECKER, FINDER, WRITER, Clue, ClueList, Found, FoundList, Verdict, VerdictList, clue_fault, find_candidates, make_puzzle, word_sets
from engine.gemini import DailyLimit, Gemini, GeminiError, output_text, plain_schema
from engine.learner import Policy, initial_policy
from engine.news.snapshot import Article, Snapshot, reading_for
from engine.player import MODEL, Turn, misfit, play
from engine.rounds import compare, finals, learn_rounds, official_check, save_forecast
from tests.conftest import ROOT

NAMES = {
    "sports": "WICKET STUMPS GOA TEAM RUNS BATTER KEEPER LEAGUE TITLE SCORE MEDAL INNINGS TOSS SPIN".split(),
    "entertainment": "ACTOR SINGER TRAILER ALBUM SEQUEL DRAMA TEASER SONG STAGE CAST COMEDY NOTE ROLE TENOR".split(),
    "current_affairs": "BUDGET TARIFF SENATE METRO RUPEE LOAN TAX TREATY ELECTION STATE CENSUS REPORT TRADE INTEREST".split(),
}


def made_up_day(day: date) -> Snapshot:
    articles = []
    for topic, names in NAMES.items():
        for i, name in enumerate(names):
            title = f"Headline about {name.lower()}" if i % 2 else f"Quiet story number {i}"
            articles.append(Article(id=f"{topic}{i}", title=title, url=f"https://example.com/{topic}/{i}", publisher="Example", topic=topic,
                                    published_at=f"{day}T12:00:00+05:30", text=f"FULLTEXT-{topic} The {name.lower()} matters here. " + "Padding words. " * 50))
    return Snapshot(news_date=day.isoformat(), provider="made-up", articles=tuple(articles))


class MadeUpModel:
    """Answers like the real models would. The player knows an answer with a chance set by `skill`."""

    def __init__(self, skill=0.7, bad_clues=()):
        self.skill, self.bad_clues, self.prompts, self.saved = skill, set(bad_clues), [], {}

    def ask(self, model, system, prompt, shape, thinking, tag=""):
        self.prompts.append((model, system, prompt))
        key = (model, prompt, tag)
        if key not in self.saved:
            self.saved[key] = self._answer(shape, prompt, tag)
        return self.saved[key]

    def _answer(self, shape, prompt, tag):
        if shape is FoundList:
            stories = re.findall(r"\[(\d+)\] .*?\nFULLTEXT-(\w+) The (\w+) matters", prompt)
            return FoundList(from_headlines=[Found(answer=w.upper(), story=int(i), topic=t, well_known=int(i) % 3 == 0) for i, t, w in stories],
                             only_inside=[Found(answer="INVENTED", story=0, topic="sports", well_known=False), Found(answer="ACTOR", story=0, topic="sports", well_known=False)])
        if shape is ClueList:
            return ClueList(clues=[Clue(answer=a, clue=f"Hint {hashlib.md5(a.encode()).hexdigest()[:6].translate(str.maketrans('abcdef', '123456'))}")
                                   for a in re.findall(r"^ANSWER: (\w+)", prompt, re.M)])
        if shape is VerdictList:
            return VerdictList(verdicts=[Verdict(answer=a, supported=a not in self.bad_clues, single_answer=True, gives_away=False, problem="")
                                         for a in re.findall(r"^ANSWER: (\w+)", prompt, re.M)])
        answers = {hashlib.md5(a.encode()).hexdigest()[:6].translate(str.maketrans("abcdef", "123456")): a for names in NAMES.values() for a in names}
        clue_id, hint = re.findall(r"^(\d+[AD]) \(.*Hint (\w+)$", prompt, re.M)[0]
        knows = random.Random(f"{hint}{tag}").random() < self.skill
        return Turn(clue_id=clue_id, guess=answers[hint] if knows else "")


@pytest.fixture(autouse=True)
def small_search(monkeypatch):
    """A full-size grid search takes seconds; these tests only need it to work."""
    monkeypatch.setattr("engine.creator.TRIES", 150)
    monkeypatch.setattr("engine.creator.LAYOUTS", 8)
    monkeypatch.setattr("engine.creator.SHORTLIST", 3)


@pytest.fixture
def site(tmp_path):
    shutil.copy(ROOT / "check_puzzle.py", tmp_path)
    for i in range(6):
        made_up_day(date(2026, 12, 1) + timedelta(days=i)).save(tmp_path)
    return tmp_path


def days(first, count):
    return [date(2026, 12, first) + timedelta(days=i) for i in range(count)]


def test_everything_runs_from_news_to_checked_final_puzzles(site, monkeypatch):
    monkeypatch.setattr("engine.rounds.LEARN_DAYS", days(1, 2))
    model = MadeUpModel()
    policy = learn_rounds(site, model, days(1, 2), say=lambda _: None)
    assert policy.version == 2 and policy.weights != initial_policy().weights
    log = (site / "improvement-log.md").read_text()
    assert "## Round 1" in log and "## Round 2" in log and "## All rounds" in log
    result = compare(site, model, days(3, 1), plays=2, say=lambda _: None)
    assert len(result["games"]) == 2 * 2 * 3
    assert "Before | After" in (site / "runs/compare/report.md").read_text()
    paths = finals(site, model, days(4, 3), say=lambda _: None)
    assert [p.name for p in paths] == ["final-1.json", "final-2.json", "final-3.json"]
    assert all(official_check(site, p) == [] for p in paths)
    assert Policy.load(site / "runs/policies/policy_v2.json") == policy  # finals teach it nothing


def test_running_again_gives_the_same_log_and_asks_nothing_new(site):
    model = MadeUpModel()
    learn_rounds(site, model, days(1, 2), say=lambda _: None)
    log, asked = (site / "improvement-log.md").read_text(), len(model.saved)
    learn_rounds(site, model, days(1, 2), say=lambda _: None)
    assert (site / "improvement-log.md").read_text() == log and len(model.saved) == asked


def test_the_player_never_sees_private_notes_or_other_topics_in_full():
    day, model = made_up_day(date(2026, 12, 1)), MadeUpModel()
    draft = make_puzzle(day, initial_policy(), model, "round-1")
    model.prompts.clear()
    play(draft.puzzle, "sports_fan", reading_for("sports_fan", day), model, "t")
    for name, _, prompt in model.prompts:
        assert name == MODEL
        assert "FULLTEXT-sports" in prompt and "FULLTEXT-entertainment" not in prompt and "FULLTEXT-current" not in prompt
        board = prompt[prompt.index("THE BOARD"):]
        assert not any(w.answer in board or w.source.url in board or w.topic in board for w in draft.puzzle.words)


def test_answers_must_be_in_the_story_and_match_its_topic():
    draft = make_puzzle(made_up_day(date(2026, 12, 1)), initial_policy(), MadeUpModel(), "round-1")
    answers = {w.answer: w.topic for w in draft.puzzle.words}
    assert "INVENTED" not in answers and answers.get("ACTOR", "entertainment") == "entertainment"
    assert all(list(answers.values()).count(t) >= 2 for t in NAMES)
    assert sum(info.well_known for info in draft.words.values()) >= 3


def test_harder_and_easier_word_sets_follow_the_policy():
    day = made_up_day(date(2026, 12, 1))
    pool = {c.answer: c for c in find_candidates(day, MadeUpModel())}
    everything, hardest, harder, easier = word_sets(pool, initial_policy().weight_list())
    assert set(hardest) < set(harder) < set(everything) and set(easier) < set(everything)
    def in_headlines(words):
        return sum(pool[w].in_headline for w in words) / len(words)
    assert in_headlines(hardest) < in_headlines(everything) < in_headlines(easier)


def test_a_word_without_an_honest_clue_is_left_out():
    day = made_up_day(date(2026, 12, 1))
    first = {w.answer for w in make_puzzle(day, initial_policy(), MadeUpModel(), "round-1").puzzle.words}
    unlucky = sorted(first)[0]
    model = MadeUpModel(bad_clues=[unlucky])
    assert unlucky not in {w.answer for w in make_puzzle(day, initial_policy(), model, "round-1").puzzle.words}
    assert {name for name, *_ in model.prompts} == {FINDER, WRITER, CHECKER}


def test_a_locked_forecast_cannot_be_changed(tmp_path):
    day, policy = made_up_day(date(2026, 12, 1)), initial_policy()
    draft = make_puzzle(day, policy, MadeUpModel(), "round-1")
    save_forecast(tmp_path, draft, policy)
    save_forecast(tmp_path, draft, policy)
    with pytest.raises(RuntimeError, match="locked"):
        save_forecast(tmp_path, draft, policy.model_copy(update={"version": 9}))


def test_faults_code_can_see_in_a_clue():
    assert clue_fault("It falls when a batter is out", "WICKET", ["BATTER"]) == "the clue gives away another answer, BATTER"
    assert clue_fault("Wick, etc.", "WICKET", []) == "the clue contains the answer"
    assert clue_fault("Elected leaders met", "ELECTION", []) == "the clue contains a form of the answer"
    assert clue_fault("It falls when a batter is out", "WICKET", []) == ""


def test_only_guesses_that_cannot_fit_are_handed_back():
    assert "7 letters" in misfit("WICKETS", "......")
    assert misfit("WICKET", "T.....") and not misfit("TICKET", "T.....") and not misfit("", "T.....")


class Scripted:
    def __init__(self, *turns):
        self.turns, self.prompts = list(turns), []

    def ask(self, model, system, prompt, shape, thinking, tag=""):
        self.prompts.append(prompt)
        return self.turns.pop(0) if self.turns else Turn(clue_id="none", guess="")


def test_a_wrong_length_guess_can_be_retried_and_a_lost_turn_is_a_fault(sample):
    day = made_up_day(date(2026, 12, 1))
    model = Scripted(Turn(clue_id="2D", guess="wickets"), Turn(clue_id="2d", guess="wicket"))
    result, faults = play(sample.model_copy(update={"plays": []}), "sports_fan", reading_for("sports_fan", day), model, "t")
    assert "WICKETS has 7 letters" in model.prompts[1]
    assert (result.attempts[0].word, result.attempts[0].guess) == ("2D", "WICKET")
    assert result.words_solved == 1 and result.gave_up and len(faults) == 3


@pytest.fixture
def api(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("GEMINI_API_KEY=SECRET\n")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(gemini.time, "sleep", lambda _: None)
    return Gemini(tmp_path)


def reply(text):
    return {"status": "completed", "steps": [{"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}


def test_answers_are_saved_and_bad_ones_are_asked_again(api, monkeypatch):
    replies = [reply("not json"), reply('{"clue_id": "1A", "guess": "GOA"}')]
    monkeypatch.setattr(api, "_post", lambda body: replies.pop(0))
    first = api.ask("m", "s", "p", Turn, "low", "a")
    assert first.guess == "GOA" and api.ask("m", "s", "p", Turn, "low", "a") == first
    monkeypatch.setattr(api, "_post", lambda body: reply(""))
    with pytest.raises(GeminiError, match="3 tries"):
        api.ask("m", "s", "p", Turn, "low", "another play")


@pytest.mark.parametrize("status, code, error", [(429, "quota_exceeded", DailyLimit), (429, "too_many_requests: limit 500 requests per day", DailyLimit), (400, "invalid SECRET", GeminiError)])
def test_limits_and_errors_are_clear_and_never_show_the_key(api, monkeypatch, status, code, error):
    def refuse(request, timeout):
        raise urllib.error.HTTPError("u", status, "x", {}, io.BytesIO(json.dumps({"error": {"code": code, "message": "m"}}).encode()))
    monkeypatch.setattr(gemini.urllib.request, "urlopen", refuse)
    with pytest.raises(error) as caught:
        api.ask("m", "s", "p", Turn, "low")
    assert "SECRET" not in str(caught.value)


def test_schema_has_no_references_and_output_text_skips_thoughts():
    assert "$" not in json.dumps(plain_schema(VerdictList)) and plain_schema(FoundList)["properties"]["only_inside"]["items"]["properties"]["topic"]["enum"]
    assert output_text(reply("x")) == "x"
