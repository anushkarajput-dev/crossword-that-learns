import json
from datetime import date, datetime, timedelta, timezone

import pytest


from engine.news.collector import INDIA, MINIMUM, WANTED, NotEnoughNews, RawArticle, collect, get_day
from engine.news.newsapi_ai import NewsApiAi, NewsApiError, parse_article
from engine.news.snapshot import MANIFEST_DIR, RAW_DIR, Snapshot, SnapshotChanged, reading_for

DAY = date(2026, 12, 16)
NOON = datetime(2026, 12, 16, 12, tzinfo=INDIA)


def made_up(topic, i, **changes):
    """A fictional article. Every headline uses its own words so none look like repeats."""
    fields = dict(
        id=f"{topic}-{i}", title=f"{topic}{i} alpha{topic}{i} beta{topic}{i} gamma{topic}{i}",
        url=f"https://example.com/{topic}/{i}", publisher="Example Times", published_at=NOON,
        text=f"BODY-{topic}-{i} " + "made-up words " * 60,
    )
    return RawArticle(**(fields | changes))


class FakeProvider:
    name = "fake"

    def __init__(self, per_topic=60, extra=None):
        self.articles = {t: [made_up(t, i) for i in range(per_topic)] for t in WANTED}
        for topic, items in (extra or {}).items():
            self.articles[topic] = items + self.articles[topic]
        self.calls = []

    def search(self, start, end, topic, page):
        self.calls.append((start, end, topic, page))
        return self.articles[topic][(page - 1) * 100:page * 100]


def titles(snapshot):
    return {a.title for a in snapshot.articles}


def test_a_normal_day_fills_every_topic():
    provider = FakeProvider()
    snapshot = collect(DAY, provider)
    for topic, wanted in WANTED.items():
        assert sum(a.topic == topic for a in snapshot.articles) == wanted
    assert provider.calls[0][:2] == (date(2026, 12, 15), DAY)
    assert collect(DAY, FakeProvider()).fingerprint == snapshot.fingerprint


@pytest.mark.parametrize("utc, kept", [
    (datetime(2026, 12, 15, 18, 29, tzinfo=timezone.utc), False),  # 23:59 the day before in India
    (datetime(2026, 12, 15, 18, 30, tzinfo=timezone.utc), True),  # midnight
    (datetime(2026, 12, 16, 18, 29, tzinfo=timezone.utc), True),  # 23:59
    (datetime(2026, 12, 16, 18, 30, tzinfo=timezone.utc), False),  # midnight, next day
])
def test_the_day_runs_midnight_to_midnight_in_india(utc, kept):
    edge = made_up("sports", 999, published_at=utc)
    snapshot = collect(DAY, FakeProvider(extra={"sports": [edge]}))
    assert (edge.title in titles(snapshot)) is kept
    assert all(a.published_at.startswith("2026-12-16") for a in snapshot.articles)


def test_unusable_articles_are_left_out_and_counted():
    bad = [
        made_up("sports", 901, text="too short"),
        made_up("sports", 902, title="Aries horoscope for today"),
        made_up("sports", 903, duplicate=True),
        made_up("sports", 904, title=" "),
    ]
    snapshot = collect(DAY, FakeProvider(extra={"sports": bad}))
    assert not {b.title for b in bad} & titles(snapshot)
    assert sum(snapshot.excluded.values()) == 4


def test_repeats_and_mixed_topic_stories_are_dropped():
    first = made_up("sports", 901, title="India beat Australia by six wickets in Perth")
    repeat = made_up("sports", 902, title="India beat Australia by six wickets in Perth Test")
    mixed = made_up("sports", 903)
    snapshot = collect(DAY, FakeProvider(extra={"sports": [first, repeat, mixed], "entertainment": [mixed]}))
    assert first.title in titles(snapshot)
    assert repeat.title not in titles(snapshot) and mixed.title not in titles(snapshot)


def test_a_thin_day_stops_with_a_clear_message():
    with pytest.raises(NotEnoughNews, match="usable sports articles"):
        collect(DAY, FakeProvider(per_topic=MINIMUM - 1))


def test_each_persona_reads_full_text_only_on_its_own_topic():
    snapshot = collect(DAY, FakeProvider())
    reading = reading_for("sports_fan", snapshot)
    assert len(reading.full_articles) == WANTED["sports"]
    assert len(reading.headlines) == WANTED["entertainment"] + WANTED["current_affairs"]
    text = reading.model_dump_json()
    assert "BODY-sports" in text and "BODY-entertainment" not in text and "BODY-current_affairs" not in text


def test_a_saved_day_is_reused_and_its_text_stays_private(tmp_path):
    provider = FakeProvider()
    saved = get_day(DAY, provider, tmp_path)
    calls = len(provider.calls)
    assert get_day(DAY, provider, tmp_path) == saved and len(provider.calls) == calls
    public = (tmp_path / MANIFEST_DIR / "2026-12-16.json").read_text()
    assert "BODY-" not in public and "https://example.com/sports/0" in public


def test_changed_articles_are_caught(tmp_path):
    get_day(DAY, FakeProvider(), tmp_path)
    path = tmp_path / RAW_DIR / "2026-12-16.json"
    path.write_text(path.read_text().replace("BODY-sports-0", "EDITED"))
    with pytest.raises(SnapshotChanged):
        Snapshot.load("2026-12-16", tmp_path)


def test_today_is_refused_because_it_is_not_over(tmp_path):
    with pytest.raises(NotEnoughNews, match="not over yet"):
        get_day(datetime.now(INDIA).date(), FakeProvider(), tmp_path)


def test_newsapi_article_is_read_correctly():
    raw = parse_article({
        "uri": "81", "title": "T", "url": "https://example.com/a", "body": "B", "isDuplicate": False,
        "dateTime": "2026-12-16T09:00:00Z", "dateTimePub": "2026-12-15T19:00:00Z", "source": {"uri": "example.com", "title": "Example"},
    })
    assert raw.published_at.astimezone(INDIA).date() == DAY and raw.publisher == "Example"
    assert parse_article({"uri": "82", "title": "no time"}) is None


def test_newsapi_key_is_required_and_never_shown(monkeypatch):
    monkeypatch.delenv("NEWSAPI_AI_KEY", raising=False)
    with pytest.raises(NewsApiError):
        NewsApiAi()
    api = NewsApiAi("SECRET")
    assert "SECRET" not in json.dumps(api.request_body(DAY - timedelta(days=1), DAY, "sports", 1))
    monkeypatch.setattr(api, "_post", lambda body: {"error": "bad key SECRET"})
    with pytest.raises(NewsApiError) as caught:
        api.search(DAY, DAY, "sports", 1)
    assert "SECRET" not in str(caught.value)
