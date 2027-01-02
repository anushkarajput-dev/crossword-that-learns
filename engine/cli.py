"""Command line. Run with: uv run python -m engine.cli <command>"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from engine.creator import CannotMakePuzzle
from engine.gemini import Gemini, GeminiError
from engine.news.collector import NotEnoughNews, get_day
from engine.news.gdelt import Gdelt, GdeltError
from engine.news.snapshot import SnapshotChanged
from engine.rounds import COMPARE_DAYS, FINAL_DAYS, LEARN_DAYS, compare, finals, learn_rounds

ROOT = Path(".")


def collect_command(days: list[date]) -> int:
    """Collect every day it can, and report the ones it cannot use."""
    provider, failed = Gdelt(), 0
    for day in days:
        try:
            snapshot = get_day(day, provider)
        except NotEnoughNews as error:
            print(f"not usable: {error}", flush=True)
            failed = 1
            continue
        topics = Counter(a.topic for a in snapshot.articles)
        print(f"{day}: {dict(topics)}, fingerprint {snapshot.fingerprint[:12]}", flush=True)
        for reason, count in sorted(snapshot.excluded.items()):
            print(f"    left out {count}: {reason}")
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(prog="engine.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="download and freeze days of news (all the days used here if none are given)")
    collect.add_argument("days", nargs="*", type=date.fromisoformat, metavar="YYYY-MM-DD")
    commands.add_parser("learn", help="five rounds: make a puzzle, play it, learn from the plays")
    commands.add_parser("compare", help="the creator before and after learning, on the same unseen days")
    commands.add_parser("final", help="the three puzzles to submit")
    args = parser.parse_args()
    try:
        if args.command == "collect":
            return collect_command(args.days or [*LEARN_DAYS, *COMPARE_DAYS, *FINAL_DAYS])
        client = Gemini(ROOT)
        try:
            {"learn": learn_rounds, "compare": compare, "final": finals}[args.command](ROOT, client)
        finally:
            print(f"{client.requests} requests sent to Gemini in this run")
    except FileNotFoundError as error:
        print(f"error: {error.filename} is missing. Run `collect`, then `learn`, before this.", file=sys.stderr)
        return 1
    except (GdeltError, GeminiError, NotEnoughNews, SnapshotChanged, CannotMakePuzzle) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
