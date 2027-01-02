"""Extra test: does the learning also work for a different player?

A different AI model plays the very same saved puzzles, with the same prompt, news and rules.
The learner then starts from the same first guesses and learns from that player instead.
Nothing here changes the official run, and no puzzle is made for the new player.

    uv run python -m engine.benchmark gemini-3.1-flash-lite
    uv run python -m engine.benchmark --learning-only qwen-3.8-27b
    uv run --with anthropic python -m engine.benchmark claude-haiku-5-5

`--learning-only` skips the puzzles of the before-and-after test, to spend less.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from engine import player
from engine.difficulty import FEATURES, WordInfo
from engine.gemini import Client
from engine.learner import Observation, Policy, initial_policy, learn, observations
from engine.models import Play, Puzzle
from engine.news.snapshot import Snapshot, reading_for
from engine.other_models import client_for
from engine.referee import MISS_LIMITS, Game
from engine.rounds import COMPARE_DAYS, LEARN_DAYS, on_target, word_error

OUT = Path("runs/benchmark")


class OtherPlayer:
    """Passes every request on unchanged, except for the model's name."""

    def __init__(self, client: Client, model: str) -> None:
        self.client, self.model = client, model

    def ask(self, model, system, prompt, shape, thinking, tag=""):
        return self.client.ask(self.model, system, prompt, shape, thinking, tag)


def saved_puzzles(root: Path) -> dict[str, tuple[Path, Path]]:
    """Name of each saved puzzle, with the file the official player's game is in and its locked forecast."""
    found = {f"round-{n}": root / f"runs/learn/round-{n}" for n in range(1, len(LEARN_DAYS) + 1)}
    paths = {name: (folder / "puzzle.json", folder / "forecast.json") for name, folder in found.items()}
    for day in COMPARE_DAYS:
        for creator in ("before", "after"):
            folder = root / f"runs/compare/{day}-{creator}"
            paths[f"{day}-{creator}"] = (folder / "play-1.json", folder / "forecast.json")
    return {name: pair for name, pair in paths.items() if pair[0].exists()}


def words_of(forecast: Path) -> dict[str, WordInfo]:
    words = json.loads(forecast.read_text(encoding="utf-8"))["words"]
    return {k: WordInfo(**{**v, "cells": tuple(tuple(c) for c in v["cells"])}) for k, v in words.items()}


def play_all(root: Path, client: Client, model: str, learning_only: bool = False, say=print) -> None:
    for name, (path, _) in saved_puzzles(root).items():
        if learning_only and not name.startswith("round-"):
            continue
        puzzle = Puzzle.model_validate_json(path.read_text(encoding="utf-8")).model_copy(update={"plays": []})
        snapshot = Snapshot.load(puzzle.news_date, root)
        plays = [player.play(puzzle, persona, reading_for(persona, snapshot), OtherPlayer(client, model), f"benchmark-{name}")[0] for persona in MISS_LIMITS]
        target = root / OUT / model / f"{name}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps([p.model_dump() for p in plays], indent=2) + "\n", encoding="utf-8")
        say(f"{model} {name}: " + ", ".join(str(p.words_solved) for p in plays))


def games_of(root: Path, model: str) -> dict[str, tuple[list[Play], list[Observation]]]:
    games = {}
    for name, (path, forecast) in saved_puzzles(root).items():
        puzzle = Puzzle.model_validate_json(path.read_text(encoding="utf-8"))
        mine = root / OUT / model / f"{name}.json"
        if model == player.MODEL:
            plays = puzzle.plays
        elif mine.exists():
            plays = [Play.model_validate(p) for p in json.loads(mine.read_text(encoding="utf-8"))]
        else:
            continue
        games[name] = (plays, [row for p in plays for row in observations(puzzle, p, words_of(forecast))])
    return games


def clashes(root: Path, model: str) -> set[tuple[str, str, str]]:
    """Guesses that could not fit the letters on the board. The player gets three tries, and its third is played as it is."""
    found = set()
    for name, (plays, _) in games_of(root, model).items():
        puzzle = Puzzle.model_validate_json(saved_puzzles(root)[name][0].read_text(encoding="utf-8"))
        for play in plays:
            board = Game(puzzle, play.persona)
            for a in play.attempts:
                if player.misfit(a.guess, board.pattern(a.word)):
                    found.add((name, play.persona, a.word))
                board.submit(a.word, a.guess)
    return found


def learned_from(games: dict) -> tuple[Policy, float, float, int]:
    """Learn round by round. Each round is scored twice before it is learned from: with the first guesses, and with what earlier rounds taught."""
    start = policy = initial_policy()
    history: list[Observation] = []
    untrained = learned = count = 0
    for n in range(1, len(LEARN_DAYS) + 1):
        rows = games[f"round-{n}"][1]
        if n > 1:
            untrained += word_error(start, rows) * len(rows)
            learned += word_error(policy, rows) * len(rows)
            count += len(rows)
        history += rows
        policy = learn(policy, history)
    return policy, untrained / count, learned / count, count


def report(root: Path) -> str:
    others = sorted(p.name for p in (root / OUT).iterdir() if p.is_dir()) if (root / OUT).exists() else []
    lines = ["# Does the learning work for other players?", "", "Written by `engine/benchmark.py`, not by hand.", "",
             "Different AI models played the very same puzzles, with the same prompt, news and rules. For each one, the learner started from the same first guesses "
             "and learned from that player alone. The sums are done afterwards, from the saved games: for every word a player tried in rounds 2 to 5, they give the chance "
             "that it would be solved, using only earlier rounds and the letters on the board at that moment.", "",
             "| Player | Average solved in rounds 1 to 5 | Prediction error, untrained | Prediction error, after learning | Change |", "|---|---|---|---|---|"]
    weights, transfer, unfit = {}, [], []
    for model in [player.MODEL, *others]:
        games = games_of(root, model)
        if not all(f"round-{n}" in games for n in range(1, len(LEARN_DAYS) + 1)):
            continue
        policy, untrained, learned, _ = learned_from(games)
        solved = [p.words_solved for n in range(1, len(LEARN_DAYS) + 1) for p in games[f"round-{n}"][0]]
        weights[model] = policy.weights
        if bad := {c for c in clashes(root, model) if c[0].startswith("round-")}:
            _, before, after, _ = learned_from({name: (plays, [r for r in rows if (name, r.persona, r.word) not in bad]) for name, (plays, rows) in games.items()})
            unfit.append(f"{model}, {len(bad)} ({after / before - 1:+.0%} without)")
        lines.append(f"| {model}{' (official)' if model == player.MODEL else ''} | {sum(solved) / len(solved):.1f} of 8 | {untrained:.3f} | {learned:.3f} | {learned / untrained - 1:+.0%} |")
        days = [d for d in COMPARE_DAYS if f"{d}-before" in games and f"{d}-after" in games]
        if days:
            rate = {c: [on_target(p.words_solved) for d in days for p in games[f"{d}-{c}"][0]] for c in ("before", "after")}
            transfer.append(f"| {model} | {len(days)} | {sum(rate['before'])} of {len(rate['before'])} | {sum(rate['after'])} of {len(rate['after'])} |")
    lines += ["", "Prediction error is log loss per guess; lower is better. It shows whether the lessons are true for that player, not whether its puzzles would hit the target. "
              "It covers four scored days, so small gaps between players mean little.", "",
              "**Known fault.** A guess that clashes with letters already on the board is handed back twice, but a third one is played as it is. Guesses this happened to: "
              + ("; ".join(unfit) or "none") + f". Official player, in every game above and below: {len(clashes(root, player.MODEL))}.",
              "", "## What was learned about each player", "", "| Weight | First guess | " + " | ".join(weights) + " |", "|---|---|" + "---|" * len(weights)]
    first = initial_policy().weights
    lines += [f"| {f} | {first[f]:+.2f} | " + " | ".join(f"{w[f]:+.2f}" for w in weights.values()) + " |" for f in FEATURES]
    if transfer:
        lines += ["", "## Puzzles tuned for the official player, played by others", "", "Games on target (5 or 6 of 8), first play only, on days not used for learning.", "",
                  "| Player | Days | Creator before learning | Creator after learning |", "|---|---|---|---|", *transfer]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    here = Path(".")
    for name in [a for a in sys.argv[1:] if not a.startswith("--")]:
        client = client_for(name, here)
        play_all(here, client, name, "--learning-only" in sys.argv, say=lambda m: print(m, flush=True))
        if getattr(client, "spent", 0):
            print(f"{name}: {client.requests} new guesses, about ${client.spent:.2f}")
    (here / OUT).mkdir(parents=True, exist_ok=True)
    (here / OUT / "report.md").write_text(report(here), encoding="utf-8")
    print("written: runs/benchmark/report.md")
