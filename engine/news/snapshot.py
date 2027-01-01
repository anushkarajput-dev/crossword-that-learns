"""A frozen day of news. Every later step works from the same snapshot.

Article text is kept in data/raw/, which git ignores. Only the manifest (headline, link,
date and a hash of the text) is public.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from engine.difficulty import PERSONA_TOPIC
from engine.models import Topic

RAW_DIR = Path("data/raw")
MANIFEST_DIR = Path("data/manifests")


class SnapshotChanged(Exception):
    """The saved articles no longer match the fingerprint taken when they were collected."""


class Article(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    title: str
    url: str
    publisher: str
    published_at: str  # ISO time in India
    topic: Topic
    text: str

    @property
    def text_hash(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    def public(self) -> dict:
        return self.model_dump(exclude={"text"}) | {"text_sha256": self.text_hash}


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    news_date: str
    provider: str
    articles: tuple[Article, ...]
    excluded: dict[str, int] = {}  # why articles were left out, and how many

    @property
    def fingerprint(self) -> str:
        content = [self.news_date, [a.public() for a in self.articles]]
        return hashlib.sha256(json.dumps(content, sort_keys=True).encode("utf-8")).hexdigest()

    def manifest(self) -> dict:
        return {
            "news_date": self.news_date,
            "provider": self.provider,
            "fingerprint": self.fingerprint,
            "excluded": self.excluded,
            "articles": [a.public() for a in self.articles],
        }

    def save(self, root: Path = Path(".")) -> None:
        for folder, content in ((RAW_DIR, self.model_dump()), (MANIFEST_DIR, self.manifest())):
            path = root / folder / f"{self.news_date}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            temporary.replace(path)

    @classmethod
    def load(cls, news_date: str, root: Path = Path(".")) -> "Snapshot":
        snapshot = cls.model_validate_json((root / RAW_DIR / f"{news_date}.json").read_text(encoding="utf-8"))
        manifest = json.loads((root / MANIFEST_DIR / f"{news_date}.json").read_text(encoding="utf-8"))
        if snapshot.fingerprint != manifest["fingerprint"]:
            raise SnapshotChanged(f"articles for {news_date} differ from the day they were collected")
        return snapshot


class Reading(BaseModel):
    """Everything one persona has read. Built from the whole day, never from the puzzle."""

    headlines: list[str]
    full_articles: list[tuple[str, str]]  # headline, text


def reading_for(persona: str, snapshot: Snapshot) -> Reading:
    """Full articles on the persona's own topic; headlines only for everything else."""
    own = PERSONA_TOPIC[persona]
    return Reading(
        headlines=[a.title for a in snapshot.articles if a.topic != own],
        full_articles=[(a.title, a.text) for a in snapshot.articles if a.topic == own],
    )
