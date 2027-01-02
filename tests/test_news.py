import gzip
import http.client
import io
import json
import random
from datetime import date, datetime, timezone

import pytest


from engine.news.collector import INDIA, MINIMUM, WANTED, NotEnoughNews, RawArticle, collect, day_bounds, get_day
from engine.news import gdelt
from engine.news.gdelt import choose_files, clean_title, join_windows, parse_listing, topic_of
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
        self.by_topic = {t: [made_up(t, i) for i in range(per_topic)] for t in WANTED}
        for topic, items in (extra or {}).items():
            self.by_topic[topic] = items + self.by_topic[topic]
        self.calls = []

    def articles(self, day):
        self.calls.append(day)
        return self.by_topic


def titles(snapshot):
    return {a.title for a in snapshot.articles}


def test_a_normal_day_fills_every_topic():
    provider = FakeProvider()
    snapshot = collect(DAY, provider)
    for topic, wanted in WANTED.items():
        assert sum(a.topic == topic for a in snapshot.articles) == wanted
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
        made_up("sports", 904, title=" "),
    ]
    snapshot = collect(DAY, FakeProvider(extra={"sports": bad}))
    assert not {b.title for b in bad} & titles(snapshot)
    assert sum(snapshot.excluded.values()) == 3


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


def windows(text, size=7):
    """Cut text the way GDELT does: one row per word, in a circle, none for lone punctuation."""
    words = text.split()
    n = len(words)
    return [
        {"ngram": w, "pos": i * 10 // n * 10, "pre": " ".join(words[(i - k) % n] for k in range(size, 0, -1)),
         "post": " ".join(words[(i + k) % n] for k in range(1, size + 1))}
        for i, w in enumerate(words) if any(c.isalnum() for c in w)
    ]


def test_windows_are_joined_back_into_the_same_text():
    text = " ".join(f"word{i % 37}x{i}" if i % 11 else "the – of" for i in range(300)) + " end."
    rows = windows(text)
    random.Random(3).shuffle(rows)
    joined, coverage = join_windows(rows)
    assert joined == text and coverage == 1.0


def test_a_text_with_missing_windows_scores_low():
    rows = windows(" ".join(f"w{i}" for i in range(200)))
    assert join_windows(rows[:60] + rows[120:])[1] < 0.9


def listing(*items):
    return gzip.compress("\n".join(json.dumps({"lang": "en", "title": "A title here", **i}, ensure_ascii=False) for i in items).encode())


def test_listing_keeps_only_indian_articles_published_that_day():
    start, end = day_bounds(DAY)
    assert start == datetime(2026, 12, 15, 18, 30, tzinfo=timezone.utc)
    good = {"url": "https://www.orissapost.com/a", "date": "2026-12-16T05:00:10.000Z", "title": "Odd\u2028line break"}
    rows = listing(
        good,
        {"url": "https://www.orissapost.com/b", "date": "2026-12-16T06:02:00.000Z"},  # no publish time of its own
        {"url": "https://www.orissapost.com/c", "date": "2026-12-16T09:00:00.000Z"},  # in the future
        {"url": "https://www.orissapost.com/d", "date": "2026-12-15T18:29:59.000Z"},  # the day before in India
        {"url": "https://www.example.com/e", "date": "2026-12-16T05:00:10.000Z"},
        good | {"url": "https://www.orissapost.com/f", "lang": "hi"},
    )
    assert [i["url"] for i in parse_listing("202612160602", rows, start, end)] == [good["url"]]


@pytest.mark.parametrize("url, title, topic", [
    ("https://www.tribuneindia.com/news/sports/x", "A quiet day", "sports"),
    ("https://www.tribuneindia.com/news/entertainment/x", "A quiet day", "entertainment"),
    ("https://ianslive.in/x", "1st WODI: India post 286", "sports"),
    ("https://ianslive.in/x", "Actor shares trailer of new film", "entertainment"),
    ("https://ianslive.in/x", "Djokovic beats Zverev to reach final", "sports"),
    ("https://ianslive.in/x", "Broken foot ends Real Madrid star's hopes", "sports"),
    ("https://ianslive.in/x", "Estranged wife to Shami on poll fight", None),
    ("https://ianslive.in/x", "Cabinet clears new rail line", "current_affairs"),
    ("https://ianslive.in/x", "Actor to play cricket captain in biopic", None),
    ("https://ianslive.in/x", "Bank fraud hits cricket board", None),
    ("https://www.pinkvilla.com/x", "A quiet day", None),
])
def test_topics(url, title, topic):
    assert topic_of(url, title) == topic


def test_site_names_are_removed_from_headlines():
    assert clean_title("Rail line  cleared - The Tribune") == "Rail line cleared"
    assert clean_title("Centre-state row - what next") == "Centre-state row - what next"


def test_a_file_with_scarce_sports_beats_a_bigger_file_of_common_news():
    def items(stamp, topic, count):
        return [{"stamp": stamp, "topic": topic}] * count
    listing = items("A", "current_affairs", 20) + items("B", "current_affairs", 40) + items("C", "sports", 5) + items("D", "other", 9)
    assert choose_files(listing)[0] == "C"
    assert set(choose_files(listing)) == {"A", "B", "C"}


def test_a_broken_download_is_tried_again(monkeypatch):
    replies = [http.client.IncompleteRead(b"half", 99), TimeoutError(), io.BytesIO(b"whole")]

    def answer(request, timeout):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(gdelt.time, "sleep", lambda _: None)
    monkeypatch.setattr(gdelt.urllib.request, "urlopen", answer)
    assert gdelt._get("https://example.com/file") == b"whole" and not replies
