"""The learner: turn how the personas played into an updated policy and a log entry."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from engine.difficulty import FEATURES, PRIOR_MEAN, PRIOR_SD, WordInfo, features, fit
from engine.forecast import Forecast, revealed_fraction
from engine.models import Play, Puzzle


class Policy(BaseModel):
    """Everything about the creator that learning may change."""

    version: int
    weights: dict[str, float]
    prior_mean: dict[str, float]
    prior_sd: dict[str, float]
    attempts_learned_from: int = 0
    clue_rules: list[str] = []  # frozen for now: only the weights learn

    def weight_list(self) -> list[float]:
        return [self.weights[name] for name in FEATURES]

    def save(self, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"policy_v{self.version}.json"
        path.write_text(json.dumps(self.model_dump(), indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> "Policy":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


def initial_policy() -> Policy:
    prior = dict(zip(FEATURES, PRIOR_MEAN))
    return Policy(version=0, weights=dict(prior), prior_mean=prior, prior_sd=dict(zip(FEATURES, PRIOR_SD)))


@dataclass(frozen=True)
class Observation:
    """One real attempt: what the model saw about the word at that moment, and whether it was solved."""

    persona: str
    word: str
    x: list[float]
    solved: bool


def observations(puzzle: Puzzle, play: Play, words: dict[str, WordInfo], faults: frozenset[str] = frozenset()) -> list[Observation]:
    """Replay a game into training rows.

    Only words the persona actually tried are used. Words left after a give-up were never
    guessed, so they say nothing here. Attempts lost to a technical fault are skipped.
    """
    answers = {w.id: w.answer for w in puzzle.words}
    solved: list[WordInfo] = []
    rows = []
    for attempt in play.attempts:
        word = words[attempt.word]
        correct = attempt.guess == answers[attempt.word]
        if attempt.word not in faults:
            rows.append(Observation(play.persona, attempt.word, features(word, play.persona, revealed_fraction(word, solved)), correct))
        if correct:
            solved.append(word)
    return rows


def learn(policy: Policy, history: list[Observation]) -> Policy:
    """Refit on every attempt so far, starting from the original beliefs each time."""
    prior_mean = [policy.prior_mean[name] for name in FEATURES]
    prior_sd = [policy.prior_sd[name] for name in FEATURES]
    weights = fit([o.x for o in history], [o.solved for o in history], prior_mean, prior_sd)
    return policy.model_copy(update={
        "version": policy.version + 1,
        "weights": dict(zip(FEATURES, weights)),
        "attempts_learned_from": len(history),
    })


_MEANING = {
    "baseline": ("words a persona has not read about are easier than assumed", "words a persona has not read about are harder than assumed"),
    "in_headline": ("a word in a headline helps more than assumed", "a word in a headline helps less than assumed"),
    "reads_topic": ("reading the topic in full helps more than assumed", "reading the topic in full helps less than assumed"),
    "clue_directness": ("direct clues help more than assumed", "direct clues help less than assumed"),
    "length": ("longer words are easier than assumed", "longer words are harder than assumed"),
    "letters_revealed": ("crossing letters help more than assumed", "crossing letters help less than assumed"),
    "well_known": ("famous words are easier than assumed", "famous words are harder than assumed"),
}


def log_entry(round_no: int, news_date: str, old: Policy, new: Policy, forecasts: dict[str, Forecast],
              plays: list[Play], used: int, player: str) -> str:
    """One improvement-log entry, written by code from the locked forecast and the recorded plays."""
    lines = [
        f"## Round {round_no}: news from {news_date}",
        "",
        f"Policy v{old.version} made this puzzle. Player `{player}` (unchanged).",
        "",
        "| Persona | Forecast | Solved | On target (5 or 6) | Gave up |",
        "|---|---|---|---|---|",
    ]
    for play in plays:
        f = forecasts[play.persona]
        hit = "yes" if 5 <= play.words_solved <= 6 else "no"
        lines.append(f"| {play.persona} | {f.expected:.1f} words, {f.on_target:.0%} on target | {play.words_solved} | {hit} | {'yes' if play.gave_up else 'no'} |")
    lines += ["", f"**What the creator changed (v{old.version} to v{new.version})**, refit on {used} attempts from this round and {new.attempts_learned_from - used} earlier:", "",
              "| Weight | Before | After | Change |", "|---|---|---|---|"]
    moves = {name: new.weights[name] - old.weights[name] for name in FEATURES}
    for name in FEATURES:
        lines.append(f"| {name} | {old.weights[name]:+.2f} | {new.weights[name]:+.2f} | {moves[name]:+.2f} |")
    biggest = max(FEATURES, key=lambda name: abs(moves[name]))
    if abs(moves[biggest]) < 0.01:
        lines += ["", "Nothing moved: the games matched the forecast closely."]
    else:
        lines += ["", f"Biggest lesson: {_MEANING[biggest][0 if moves[biggest] > 0 else 1]}."]
    return "\n".join(lines) + "\n"
