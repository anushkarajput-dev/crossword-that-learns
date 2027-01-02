"""Checks the official results again, from the files in this repo alone. Sends nothing to any AI and changes nothing.

    uv run python -m engine.verify
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from engine.benchmark import words_of
from engine.difficulty import solve_probability
from engine.forecast import forecast, play_order
from engine.learner import Policy, initial_policy, learn, observations
from engine.models import Puzzle
from engine.player import misfit
from engine.referee import Game
from engine.rounds import COMPARE_DAYS, COMPARE_PLAYS, FINAL_DAYS, LEARN_DAYS, official_check, word_error
from engine.validate import draft_errors, play_errors, submission_errors

ROOT = Path.cwd()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_game(path, forecast_path, policy, day, puzzle_id):
    puzzle = Puzzle.model_validate_json(path.read_text(encoding="utf-8"))
    errors = draft_errors(puzzle) + play_errors(puzzle) + official_check(ROOT, path)
    if puzzle_id.startswith("final-"):
        errors += submission_errors(puzzle)
    require(not errors, f"{path}: {errors}")
    require((puzzle.news_date, puzzle.puzzle_id) == (str(day), puzzle_id), f"{path}: wrong date or ID")
    saved = json.loads(forecast_path.read_text(encoding="utf-8"))
    require(saved["policy_version"] == policy.version, f"{path}: wrong policy")
    require((saved["news_date"], saved["puzzle_id"]) == (str(day), puzzle_id), f"{path}: forecast mismatch")
    require(saved["answers"] == [word.answer for word in puzzle.words], f"{path}: wrong answers")
    words = words_of(forecast_path)
    manifest = json.loads(Path(f"data/manifests/{day}.json").read_text(encoding="utf-8"))
    articles = {a["url"]: a for a in manifest["articles"]}
    for word in puzzle.words:
        article = articles[word.source.url]
        require(article["published_at"][:10] == str(day) and article["title"] == word.source.title
                and article["topic"] == word.topic, f"{path}: source mismatch for {word.id}")
        info = words[word.id]
        require(list(info.cells) == word.cells() and info.topic == word.topic
                and info.length == len(word.answer), f"{path}: features mismatch for {word.id}")
    rows, first = [], 0
    for play in puzzle.plays:
        estimate = forecast(policy.weight_list(), list(words.values()), play.persona)
        stored = saved["forecasts"][play.persona]
        pairs = [(getattr(estimate, k), stored[k]) for k in ("expected", "on_target", "gives_up")]
        pairs.extend(zip(estimate.distribution, stored["distribution"], strict=True))
        require(all(math.isclose(a, b, abs_tol=1e-9) for a, b in pairs), f"{path}: forecast mismatch")
        order = play_order(policy.weight_list(), list(words.values()), play.persona)
        first += order[0].id == play.attempts[0].word
        board = Game(puzzle, play.persona)
        for attempt in play.attempts:
            issue = misfit(attempt.guess, board.pattern(attempt.word))
            require(not issue, f"{path}: {play.persona}: {issue}")
            board.submit(attempt.word, attempt.guess)
        require(board.result() == play, f"{path}: bad replay")
        rows.extend(observations(puzzle, play, words))
    return puzzle, rows, first


def hits(puzzle):
    return sum(play.words_solved in (5, 6) for play in puzzle.plays)


def main():
    policies = [Policy.load(Path(f"runs/policies/policy_v{i}.json")) for i in range(len(LEARN_DAYS) + 1)]
    require(policies[0] == initial_policy(), "v0 does not match the starting policy")
    history, target, first = [], 0, 0
    for number, day in enumerate(LEARN_DAYS, 1):
        name = f"round-{number}"
        folder = Path("runs/learn") / name
        puzzle, rows, agreement = read_game(folder / "puzzle.json", folder / "forecast.json",
                                            policies[number - 1], day, name)
        history.extend(rows)
        target += hits(puzzle)
        first += agreement
        new = learn(policies[number - 1], history)
        saved = policies[number]
        require(new.attempts_learned_from == saved.attempts_learned_from and
                all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(new.weight_list(), saved.weight_list())),
                f"v{number} differs from the refit. Check for technical faults excluded from training.")
        print(f"{name} {day}: {hits(puzzle)}/3 on target, v{number} reproduced")
    games = 3 * len(LEARN_DAYS)
    print(f"Training: {target}/{games} on target, {len(history)} attempts, {first}/{games} first choices matched")
    total, count = 0, 0
    for number, day in enumerate(FINAL_DAYS, 1):
        name = f"final-{number}"
        path = Path("finals") / f"{name}.json"
        if not path.exists():
            print(f"Missing: {path} ({day})")
            continue
        puzzle, rows, _ = read_game(path, Path("runs/finals") / name / "forecast.json", policies[-1], day, name)
        print(f"{name} {day}: {hits(puzzle)}/3 on target, checker passed")
        if number == 2:
            answers = {word.id: word.answer for word in puzzle.words}
            print("  Sports fan, conditional solve probability on each actual turn (v0 → v5)")
            for row in rows:
                if row.persona == "sports_fan":
                    before = solve_probability(policies[0].weight_list(), row.x)
                    after = solve_probability(policies[-1].weight_list(), row.x)
                    result = "solved" if row.solved else "missed"
                    print(f"  {row.word} {answers[row.word]}: {before:.1%} → {after:.1%}, {result}")
        total += hits(puzzle)
        count += 3
    print(f"Finals: {total}/{count} on target")
    paired_rows = []
    for day in COMPARE_DAYS:
        scores = {}
        day_rows = []
        for arm, policy in (("before", policies[0]), ("after", policies[-1])):
            name = f"compare-{day}-{arm}"
            folder = Path("runs/compare") / f"{day}-{arm}"
            scores[arm] = []
            for trial in range(1, COMPARE_PLAYS + 1):
                path = folder / f"play-{trial}.json"
                if path.exists():
                    puzzle, rows, _ = read_game(path, folder / "forecast.json", policy, day, name)
                    day_rows.extend(rows)
                    scores[arm].append(hits(puzzle))
        if any(len(games) != COMPARE_PLAYS for games in scores.values()):
            print(f"{day}: incomplete pair, excluded")
            continue
        paired_rows.extend(day_rows)
        print(f"{day}: before {sum(scores['before'])}/{3*COMPARE_PLAYS}, after {sum(scores['after'])}/{3*COMPARE_PLAYS}")
    if paired_rows:
        print("Paired days, conditional word log loss (v0, v5):",
              *(round(word_error(policy, paired_rows), 4) for policy in (policies[0], policies[-1])))


if __name__ == "__main__":
    main()
