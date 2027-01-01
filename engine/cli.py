"""Command line. Run with: uv run python -m engine.cli <command>"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date

from engine.news.collector import NotEnoughNews, get_day
from engine.news.newsapi_ai import NewsApiAi, NewsApiError
from engine.news.snapshot import SnapshotChanged


def collect_command(days: list[date]) -> None:
    provider = NewsApiAi()
    for day in days:
        before = provider.searches
        snapshot = get_day(day, provider)
        topics = Counter(a.topic for a in snapshot.articles)
        print(f"{day}: {dict(topics)}, {provider.searches - before} searches used, fingerprint {snapshot.fingerprint[:12]}")
        for reason, count in sorted(snapshot.excluded.items()):
            print(f"    left out {count}: {reason}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="engine.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="download and freeze one or more days of news")
    collect.add_argument("days", nargs="+", type=date.fromisoformat, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    try:
        collect_command(args.days)
    except (NewsApiError, NotEnoughNews, SnapshotChanged) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
