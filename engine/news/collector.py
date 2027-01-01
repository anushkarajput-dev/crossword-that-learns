"""Turn a provider's raw results into one clean, frozen day of news."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from engine.news.snapshot import RAW_DIR, Article, Snapshot

INDIA = timezone(timedelta(hours=5, minutes=30))
WANTED = {"sports": 35, "entertainment": 35, "current_affairs": 40}
MINIMUM = 12  # per topic; fewer than this and the day is not usable
MAX_PAGES = 4
MIN_TEXT = 600  # characters; shorter usually means a cut-off article or a photo caption
NOT_NEWS = re.compile(r"\b(horoscope|live updates?|live blog|live score|watch:|in pics|photos:|wordle|lottery|sponsored)\b", re.I)


class NotEnoughNews(Exception):
    pass


@dataclass(frozen=True)
class RawArticle:
    id: str
    title: str
    url: str
    publisher: str
    published_at: datetime  # must carry a timezone
    text: str
    duplicate: bool = False


class Provider(Protocol):
    name: str

    def search(self, start: date, end: date, topic: str, page: int) -> list[RawArticle]: ...


def _headline_words(title: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", title.lower()))


def _same_story(a: frozenset[str], b: frozenset[str]) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) >= 0.7


def _reject_reason(raw: RawArticle, day: date) -> str | None:
    if raw.published_at.astimezone(INDIA).date() != day:
        return "published on another day (India time)"
    if raw.duplicate:
        return "marked as a duplicate"
    if not raw.title.strip() or not raw.url.startswith(("http://", "https://")):
        return "no headline or link"
    if NOT_NEWS.search(raw.title):
        return "not a news story"
    if len(raw.text.strip()) < MIN_TEXT:
        return "text missing or too short"
    return None


def collect(day: date, provider: Provider) -> Snapshot:
    """One Indian calendar day, midnight to midnight, in a fixed order."""
    excluded: Counter[str] = Counter()
    candidates: dict[str, list[RawArticle]] = {}
    for topic, wanted in WANTED.items():
        seen: dict[str, RawArticle] = {}
        for page in range(1, MAX_PAGES + 1):
            # An Indian day starts at 18:30 the evening before in UTC, so ask for both UTC days.
            batch = provider.search(day - timedelta(days=1), day, topic, page)
            for raw in batch:
                if raw.url in seen:
                    continue
                reason = _reject_reason(raw, day)
                if reason:
                    excluded[reason] += 1
                else:
                    seen[raw.url] = raw
            # Collect spares, because some are dropped below as repeats or mixed-topic stories.
            if not batch or len(seen) >= wanted * 1.5:
                break
        candidates[topic] = list(seen.values())

    topics_per_url = Counter(raw.url for raws in candidates.values() for raw in raws)
    articles: list[Article] = []
    stories: list[frozenset[str]] = []
    for topic, raws in candidates.items():
        kept = 0
        for raw in raws:
            if kept == WANTED[topic]:
                break
            words = _headline_words(raw.title)
            if topics_per_url[raw.url] > 1:
                excluded["belongs to two topics"] += 1  # unclear which persona reads it in full
                continue
            if any(_same_story(words, other) for other in stories):
                excluded["same story as another article"] += 1
                continue
            stories.append(words)
            kept += 1
            articles.append(Article(
                id=raw.id, title=raw.title.strip(), url=raw.url, publisher=raw.publisher, topic=topic,
                published_at=raw.published_at.astimezone(INDIA).isoformat(), text=raw.text.strip(),
            ))
        if kept < MINIMUM:
            raise NotEnoughNews(f"{day}: only {kept} usable {topic} articles, need {MINIMUM}. Left out: {dict(excluded)}")
    return Snapshot(news_date=day.isoformat(), provider=provider.name, articles=tuple(articles), excluded=dict(excluded))


def get_day(day: date, provider: Provider, root: Path = Path(".")) -> Snapshot:
    """Use the saved snapshot if there is one; a collected day is never fetched again."""
    if (root / RAW_DIR / f"{day.isoformat()}.json").exists():
        return Snapshot.load(day.isoformat(), root)
    if day >= datetime.now(INDIA).date():
        raise NotEnoughNews(f"{day} is not over yet in India, so its news is incomplete")
    snapshot = collect(day, provider)
    snapshot.save(root)
    return snapshot
