"""Run the whole thing: five learning rounds, the before-and-after test, and the final puzzles.

Every step is saved and every model answer is kept, so running a command again carries on
from where it stopped and gives the same result.
"""
from __future__ import annotations

import importlib.util
import json
import math
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

from engine.creator import Draft, make_puzzle
from engine.difficulty import solve_probability
from engine.gemini import Client
from engine.learner import Observation, Policy, initial_policy, learn, log_entry, observations
from engine.models import MISS_LIMITS, Puzzle
from engine.news.snapshot import Snapshot, reading_for
from engine.player import PLAYER_ID, play
from engine.validate import play_errors, submission_errors

# 25 December is skipped: GDELT had very little Indian sport on Christmas Day.
LEARN_DAYS = [date(2026, 12, d) for d in (21, 22, 23, 24, 26)]
COMPARE_DAYS = [date(2026, 12, 27) + timedelta(days=i) for i in range(4)]
FINAL_DAYS = [date(2026, 12, 31) + timedelta(days=i) for i in range(3)]
COMPARE_PLAYS = 2
RUNS, FINALS, LOG = Path("runs"), Path("finals"), Path("improvement-log.md")


def _write(path: Path, content: dict | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, indent=2, ensure_ascii=False) + "\n"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def save_forecast(folder: Path, draft: Draft, policy: Policy) -> None:
    """Written before the first guess. A later run may only confirm it, never change it."""
    content = {
        "policy_version": policy.version,
        "puzzle_id": draft.puzzle.puzzle_id,
        "news_date": draft.puzzle.news_date,
        "answers": [w.answer for w in draft.puzzle.words],
        "forecasts": {persona: asdict(f) for persona, f in draft.forecasts.items()},
        "words": {word_id: asdict(info) for word_id, info in draft.words.items()},
    }
    path = folder / "forecast.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != json.loads(json.dumps(content)):
            raise RuntimeError(f"{path} was locked with a different forecast; move the old run away before starting a new one")
        return
    _write(path, content)


def play_everyone(draft: Draft, snapshot: Snapshot, client: Client, trial: str) -> tuple[Puzzle, list[Observation], int]:
    """All three personas play. Returns the puzzle with plays, the training rows and the fault count."""
    plays, rows, faulty = [], [], 0
    for persona in MISS_LIMITS:
        result, faults = play(draft.puzzle, persona, reading_for(persona, snapshot), client, trial)
        plays.append(result)
        rows += observations(draft.puzzle, result, draft.words, faults)
        faulty += len(faults)
    puzzle = draft.puzzle.model_copy(update={"plays": plays})
    if errors := play_errors(puzzle):
        raise RuntimeError(f"{puzzle.puzzle_id}: {errors}")
    return puzzle, rows, faulty


def puzzle_mix(draft: Draft) -> str:
    """The choices that make a puzzle easy or hard, in words."""
    words = draft.words.values()
    return (f"{sum(w.in_headline for w in words)} headline words, {sum(w.well_known for w in words)} well known, "
            f"{sum(w.directness == 1 for w in words)} direct and {sum(w.directness == -1 for w in words)} tricky clues")


def on_target(solved: int) -> bool:
    return 5 <= solved <= 6


def learn_rounds(root: Path, client: Client, days: list[date] = LEARN_DAYS, say=print) -> Policy:
    policy, history = initial_policy(), []
    policy.save(root / RUNS / "policies")
    log = ["# Improvement log", "", "Written by `engine/learner.py` and `engine/rounds.py`, not by hand.", "",
           f"Player: `{PLAYER_ID}`. Target: each persona solves 5 or 6 of 8.", ""]
    summary = []
    for number, day in enumerate(days, start=1):
        snapshot = Snapshot.load(day.isoformat(), root)
        folder = root / RUNS / "learn" / f"round-{number}"
        draft = make_puzzle(snapshot, policy, client, f"round-{number}")
        save_forecast(folder, draft, policy)
        say(f"round {number} ({day}): " + ", ".join(w.answer for w in draft.puzzle.words))
        puzzle, rows, faulty = play_everyone(draft, snapshot, client, f"round-{number}")
        _write(folder / "puzzle.json", puzzle.model_dump())
        history += rows
        new = learn(policy, history)
        new.save(root / RUNS / "policies")
        log.append(log_entry(number, day.isoformat(), policy, new, draft.forecasts, puzzle.plays, len(rows), PLAYER_ID))
        if faulty:
            log.append(f"{faulty} turns were lost to technical faults and not learned from.\n")
        summary.append((number, day, policy.version, puzzle.plays, draft.forecasts, puzzle_mix(draft)))
        say("   solved " + ", ".join(f"{p.persona} {p.words_solved}" for p in puzzle.plays))
        policy = new
        _write(root / LOG, "\n".join(log + _summary(summary)))
    return policy


def _summary(rounds: list[tuple]) -> list[str]:
    lines = ["## All rounds", "", "| Round | News | Policy | Puzzle it made | Solved (sports, entertainment, current affairs) | On target | Average forecast miss |", "|---|---|---|---|---|---|---|"]
    for number, day, version, plays, forecasts, mix in rounds:
        miss = sum(abs(forecasts[p.persona].expected - p.words_solved) for p in plays) / len(plays)
        lines.append(f"| {number} | {day} | v{version} | {mix} | {', '.join(str(p.words_solved) for p in plays)} | {sum(on_target(p.words_solved) for p in plays)} of 3 | {miss:.1f} words |")
    return lines + ["", "Each round uses different news, so one round being better than another proves little. The fair test is in `runs/compare/report.md`.", ""]


def word_error(policy: Policy, rows: list[Observation]) -> float:
    """Average surprise per guess (log loss) when this policy predicts these guesses. Lower is better."""
    total = 0.0
    for row in rows:
        p = min(max(solve_probability(policy.weight_list(), row.x), 1e-6), 1 - 1e-6)
        total -= math.log(p if row.solved else 1 - p)
    return total / len(rows)


def compare(root: Path, client: Client, days: list[date] = COMPARE_DAYS, plays: int = COMPARE_PLAYS, say=print) -> dict:
    """The creator before learning against the creator after, on the same unseen days and the same player."""
    policies = {"before": Policy.load(root / RUNS / "policies" / "policy_v0.json"),
                "after": Policy.load(root / RUNS / "policies" / f"policy_v{len(LEARN_DAYS)}.json")}
    games: list[dict] = []
    rows: list[Observation] = []
    for day in days:
        snapshot = Snapshot.load(day.isoformat(), root)
        for name, policy in policies.items():
            draft = make_puzzle(snapshot, policy, client, f"compare-{day}-{name}")
            folder = root / RUNS / "compare" / f"{day}-{name}"
            save_forecast(folder, draft, policy)
            for trial in range(1, plays + 1):
                puzzle, found, _ = play_everyone(draft, snapshot, client, f"compare-{day}-{trial}")
                _write(folder / f"play-{trial}.json", puzzle.model_dump())
                rows += found
                games += [{"day": day.isoformat(), "creator": name, "trial": trial, "persona": p.persona, "solved": p.words_solved,
                           "gave_up": p.gave_up, "forecast": draft.forecasts[p.persona].expected} for p in puzzle.plays]
            say(f"{day} {name}: " + ", ".join(str(g["solved"]) for g in games[-3 * plays:]))
    result = {"player": PLAYER_ID, "games": games, "guesses": len(rows),
              "word_error": {name: word_error(policy, rows) for name, policy in policies.items()}}
    _write(root / RUNS / "compare" / "results.json", result)
    _write(root / RUNS / "compare" / "report.md", compare_report(result))
    return result


def compare_report(result: dict) -> str:
    games = result["games"]
    days = sorted({g["day"] for g in games})

    def rate(name: str, **match) -> tuple[int, int]:
        chosen = [g for g in games if g["creator"] == name and all(g[k] == v for k, v in match.items())]
        return sum(on_target(g["solved"]) for g in chosen), len(chosen)

    def mean(name: str, value) -> float:
        chosen = [value(g) for g in games if g["creator"] == name]
        return sum(chosen) / len(chosen)

    def cell(name: str, **match) -> str:
        hit, total = rate(name, **match)
        return f"{hit} of {total} ({hit / total:.0%})"

    lines = ["# Is the improvement real?", "", "Written by `engine/rounds.py`, not by hand.", "",
             f"The creator before learning (v0) and after five rounds (v5) each made a puzzle from the same {len(days)} days of news that neither had seen. "
             f"The same player (`{result['player']}`) played each puzzle {max(g['trial'] for g in games)} times.", "",
             "| | Before | After |", "|---|---|---|", f"| Games on target (5 or 6 of 8) | {cell('before')} | {cell('after')} |"]
    lines += [f"| {persona} on target | {cell('before', persona=persona)} | {cell('after', persona=persona)} |" for persona in MISS_LIMITS]
    lines += [
        f"| Average words solved | {mean('before', lambda g: g['solved']):.1f} | {mean('after', lambda g: g['solved']):.1f} |",
        f"| Average distance from the target | {mean('before', lambda g: max(5 - g['solved'], g['solved'] - 6, 0)):.2f} | {mean('after', lambda g: max(5 - g['solved'], g['solved'] - 6, 0)):.2f} words |",
        f"| Average forecast miss | {mean('before', lambda g: abs(g['forecast'] - g['solved'])):.1f} | {mean('after', lambda g: abs(g['forecast'] - g['solved'])):.1f} words |",
        f"| Error when predicting each of the {result['guesses']} guesses (log loss, lower is better) | {result['word_error']['before']:.3f} | {result['word_error']['after']:.3f} |",
        "", "By day, games on target:", "", "| Day | Before | After |", "|---|---|---|"]
    lines += [f"| {day} | {cell('before', day=day)} | {cell('after', day=day)} |" for day in days]
    better = sum(rate("after", day=d)[0] > rate("before", day=d)[0] for d in days)
    worse = sum(rate("after", day=d)[0] < rate("before", day=d)[0] for d in days)
    lines += ["", f"The learned creator did better on {better} of {len(days)} days and worse on {worse}. With only {len(days)} days this is a small test: "
              "games on the same day share the same news and puzzle, so they are not independent, and a small gap could be luck.", ""]
    return "\n".join(lines)


def official_check(root: Path, path: Path) -> list[str]:
    """Run the supplied checker, unchanged, on one saved file."""
    spec = importlib.util.spec_from_file_location("check_puzzle", root / "check_puzzle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.check(json.loads(path.read_text(encoding="utf-8"))) or [])


def finals(root: Path, client: Client, days: list[date] = FINAL_DAYS, say=print) -> list[Path]:
    """The puzzles to submit, made by the learned creator. Nothing is learned from them."""
    policy = Policy.load(root / RUNS / "policies" / f"policy_v{len(LEARN_DAYS)}.json")
    paths = []
    for number, day in enumerate(days, start=1):
        snapshot = Snapshot.load(day.isoformat(), root)
        draft = make_puzzle(snapshot, policy, client, f"final-{number}")
        save_forecast(root / RUNS / "finals" / f"final-{number}", draft, policy)
        puzzle, _, _ = play_everyone(draft, snapshot, client, f"final-{number}")
        if errors := submission_errors(puzzle):
            raise RuntimeError(f"final-{number}: {errors}")
        path = root / FINALS / f"final-{number}.json"
        _write(path, puzzle.model_dump())
        if problems := official_check(root, path):
            raise RuntimeError(f"final-{number} fails the supplied checker: {problems}")
        say(f"final-{number} ({day}) passes the supplied checker. Solved: " + ", ".join(f"{p.persona} {p.words_solved}" for p in puzzle.plays))
        paths.append(path)
    return paths
