"""NewsAPI.ai (Event Registry) as the news source. The only file that knows about this service.

Needs a key in NEWSAPI_AI_KEY. Each page of results costs one token.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone

from engine.news.collector import RawArticle

ENDPOINT = "https://eventregistry.org/api/v1/article/getArticles"
INDIA_URI = "http://en.wikipedia.org/wiki/India"
# Only the entertainment name is confirmed by their docs; check the others on the first real run.
# A wrong name returns no articles, which stops the collector with a clear message.
CATEGORIES = {
    "sports": ["news/Sports"],
    "entertainment": ["news/Arts_and_Entertainment"],
    "current_affairs": ["news/Politics", "news/Business", "news/Technology"],
}


class NewsApiError(Exception):
    pass


def parse_article(item: dict) -> RawArticle | None:
    """None if the article has no time we can trust."""
    stamp = item.get("dateTimePub") or item.get("dateTime")
    if not stamp:
        return None
    published = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return RawArticle(
        id=str(item["uri"]), title=item.get("title") or "", url=item.get("url") or "",
        publisher=(item.get("source") or {}).get("title") or "", published_at=published,
        text=item.get("body") or "", duplicate=bool(item.get("isDuplicate")),
    )


class NewsApiAi:
    name = "newsapi.ai"

    def __init__(self, key: str | None = None) -> None:
        self._key = key or os.environ.get("NEWSAPI_AI_KEY", "")
        if not self._key:
            raise NewsApiError("set NEWSAPI_AI_KEY to your NewsAPI.ai key")
        self.searches = 0

    def request_body(self, start: date, end: date, topic: str, page: int) -> dict:
        return {
            "action": "getArticles", "resultType": "articles", "dataType": ["news"], "lang": "eng",
            "sourceLocationUri": INDIA_URI, "categoryUri": CATEGORIES[topic], "categoryOper": "or",
            "dateStart": start.isoformat(), "dateEnd": end.isoformat(), "isDuplicateFilter": "skipDuplicates",
            "articlesPage": page, "articlesCount": 100, "articlesSortBy": "sourceImportance", "articleBodyLen": -1,
        }

    def search(self, start: date, end: date, topic: str, page: int) -> list[RawArticle]:
        reply = self._post(self.request_body(start, end, topic, page))
        if "error" in reply:
            raise NewsApiError(str(reply["error"]).replace(self._key, "***"))
        results = reply.get("articles", {}).get("results", [])
        return [raw for raw in map(parse_article, results) if raw]

    def _post(self, body: dict) -> dict:
        data = json.dumps(body | {"apiKey": self._key}).encode("utf-8")
        for attempt in range(4):
            request = urllib.request.Request(ENDPOINT, data=data, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    self.searches += 1
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise NewsApiError(f"NewsAPI.ai answered {error.code}") from None
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == 3:
                    raise NewsApiError(f"could not reach NewsAPI.ai: {error}") from None
            time.sleep(2 ** attempt)
        raise AssertionError("unreachable")
