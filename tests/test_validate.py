import copy

import pytest

from engine.models import Puzzle
from engine.validate import clue_contains_answer, draft_errors, play_errors


def test_sample_passes_both_checkers(sample, sample_dict, official_check):
    assert official_check(sample_dict) == []
    assert draft_errors(sample) == []
    assert play_errors(sample) == []


def test_our_format_round_trips_to_the_official_format(sample, official_check):
    assert official_check(sample.model_dump()) == []


def _set_row(d, r, text):
    d["grid"][r] = text


BROKEN_DRAFTS = {
    "short grid": lambda d: d["grid"].pop(),
    "lower-case letter": lambda d: _set_row(d, 0, "t#####W##"),
    "two-letter side run": lambda d: _set_row(d, 0, "TA####W##"),
    "isolated letter": lambda d: _set_row(d, 0, "T##X##W##"),
    "missing word": lambda d: d["words"].pop(),
    "wrong start": lambda d: d["words"][0].update(row=2),
    "wrong id": lambda d: d["words"][0].update(id="9D"),
    "clue gives the answer away": lambda d: d["words"][0].update(clue="A T-RA I LER for the film"),
    "source from another day": lambda d: d["words"][0]["source"].update(published_date="2026-12-29"),
    "bad url": lambda d: d["words"][0]["source"].update(url="httpx"),
    "empty clue": lambda d: d["words"][0].update(clue=" "),
    "bad date": lambda d: d.update(news_date="2026-13-40"),
}


@pytest.mark.parametrize("name", BROKEN_DRAFTS)
def test_broken_drafts_fail(name, sample_dict):
    broken = copy.deepcopy(sample_dict)
    BROKEN_DRAFTS[name](broken)
    assert draft_errors(Puzzle.model_validate(broken)) != []


def test_disconnected_grid_fails():
    grid = ["CAT######", "#########", "DOG######"] + ["#########"] * 6
    words = [
        dict(id="1A", direction="across", row=1, col=1, answer="CAT", clue="x", topic="other",
             source=dict(title="t", url="https://example.com/a", published_date="2026-12-30")),
        dict(id="2A", direction="across", row=3, col=1, answer="DOG", clue="y", topic="other",
             source=dict(title="t", url="https://example.com/b", published_date="2026-12-30")),
    ]
    puzzle = Puzzle(puzzle_id="p", news_date="2026-12-30", grid=grid, words=words)
    assert "words are not all connected" in draft_errors(puzzle)


def _sports(sample_dict, attempts, gave_up, solved):
    d = copy.deepcopy(sample_dict)
    d["plays"][0].update(attempts=[{"word": w, "guess": g} for w, g in attempts], gave_up=gave_up, words_solved=solved)
    return d


def test_attempt_after_giving_up_fails_both_checkers(sample_dict, official_check):
    d = _sports(sample_dict, [("2D", ""), ("5D", ""), ("1D", ""), ("3A", "")], True, 0)
    assert official_check(d) != []
    assert play_errors(Puzzle.model_validate(d)) != []


def test_we_are_stricter_than_the_official_checker(sample_dict, official_check):
    empty = _sports(sample_dict, [], False, 0)
    repeated = _sports(sample_dict, [("2D", "WICKET")] * 8, False, 1)
    for d in (empty, repeated):
        assert official_check(d) == []
        assert play_errors(Puzzle.model_validate(d)) != []


def test_missing_persona_fails(sample_dict):
    d = copy.deepcopy(sample_dict)
    d["plays"].pop()
    assert play_errors(Puzzle.model_validate(d)) != []


def test_clue_test_matches_the_official_one():
    assert clue_contains_answer("Hit from the new artist", "WAR")
    assert not clue_contains_answer("Two-minute preview that broke a record", "TRAILER")
