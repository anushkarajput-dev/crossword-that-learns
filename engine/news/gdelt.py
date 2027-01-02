"""GDELT as the news source: free, no key. The only file that knows about this service.

GDELT publishes two files for most minutes of the day: a list of the articles it saw
(headline, link, publish time) and the same articles cut into short overlapping windows of
words. We read the lists for one Indian day, choose the few minutes that hold the most
useful articles, and join the windows back into text.

Data: the GDELT Project, https://www.gdeltproject.org/. Article text belongs to its
publishers, so it is never committed.
"""
from __future__ import annotations

import gzip
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from engine.news.collector import WANTED, RawArticle, day_bounds

BASE = "https://data.gdeltproject.org/gdeltv3"
HEADERS = {"User-Agent": "crossword-that-learns/0.1 (student project)"}
CACHE = Path("data/raw/gdelt")
MAX_FILES = 18  # text files per day, roughly 40 MB each
PRIORITY = {"sports": 3}  # GDELT holds little sport, so files with any are worth more
SPARE = 1.3  # fetch a few more than wanted, because some are dropped later
MIN_COVERAGE = 0.9  # share of an article's windows that must join into one piece

# English-language Indian publishers that state their own publish time.
PUBLISHERS = {
    "avenuemail.in": "The Avenue Mail", "business-standard.com": "Business Standard", "businesstoday.in": "Business Today",
    "deccanchronicle.com": "Deccan Chronicle", "filmibeat.com": "Filmibeat", "freepressjournal.in": "Free Press Journal",
    "glamsham.com": "Glamsham", "heraldgoa.in": "Herald Goa", "ianslive.in": "IANS", "ibtimes.co.in": "International Business Times India",
    "indiablooms.com": "India Blooms", "navhindtimes.in": "The Navhind Times", "oneindia.com": "Oneindia", "orissapost.com": "OrissaPost",
    "outlookindia.com": "Outlook India", "pinkvilla.com": "Pinkvilla", "siasat.com": "The Siasat Daily", "tribuneindia.com": "The Tribune",
}
_SUFFIX = re.compile(r"\s+[-|–]\s*(the tribune|business ?today|orissapost|business standard( news)?|deccan chronicle|outlook india|filmibeat|oneindia( news)?|the siasat daily.*|pinkvilla|free press journal|ians( live)?|herald goa|ibtimes india)\s*$", re.I)

_SPORTS_URL = re.compile(r"/(sports?|cricket|football|ipl)(/|-)")
_FILM_URL = re.compile(r"/(entertainment|bollywood|movies?|cinema|television|tv|music|hollywood|web-series|ott|showbiz|celebrit\w+)/")
_NEWS_URL = re.compile(r"/(india|nation|national|politics|business|economy|markets?|companies|industry|finance|technology|tech|world|international|news|elections?)/")
_SPORTS = re.compile(
    r"\b(cricket\w*|ipl|wpl|wodi|odis?|t20i?s?|(1st|2nd|3rd|4th|5th) test|test (match|series|squad)|wickets?|batters?|bowlers?|pacer|innings|all-?rounder|ranji|"
    r"football\w*|fifa|isl|i-league|afc|hockey|badminton|tennis|chess|grandmaster|kabaddi|athletics|marathon|wrestlers?|boxers?|boxing|olympics?|paralympics?|"
    r"asian games|commonwealth games|formula 1|f1|grand prix|premier league|champions league|la liga|grand slam|australian open|world cup|world championships?|u-?19|"
    r"test career|bcci|big bash|bbl|psl|sa20|ilt20|vijay hazare|border-gavaskar|ashes|kohli|rohit sharma|bumrah|dhoni|gambhir|shami|siraj|jadeja|sooryavanshi|shubman|mandhana|harmanpreet|"
    r"arsenal|chelsea|liverpool|aston villa|manchester (united|city)|man (united|city)|real madrid|barcelona|mohun bagan|messi|ronaldo|mbappe|haaland|ballon d.or|goalkeeper|"
    r"djokovic|alcaraz|sinner|swiatek|sabalenka|rybakina|gukesh|praggnanandhaa|carlsen|sindhu|neeraj chopra|manu bhaker|verstappen|lando norris|"
    r"(head|batting|bowling|fielding) coach|rapid champion|blitz championship|athletes|taekwondo|wushu|archery|weightlifting|shooting championship|khelo india|national games|hil)\b", re.I)
_FILM = re.compile(
    r"\b(films?|movies?|actors?|actress|trailer|teaser|box office|songs?|albums?|singer|ott|netflix|prime video|jiohotstar|web series|bollywood|tollywood|kollywood|"
    r"hollywood|filmmaker|bigg boss|biopic|sequel|star cast|co-star|blockbuster|rapper|playback|sitcom|oscars?|grammys?|golden globes?)\b", re.I)
# A sports word in one of these headlines usually means a crime, business or politics story.
_NOT_SPORT = re.compile(r"\b(bank|fraud|stocks?|shares|ipo|scam|police|court|minister|congress|bjp|rld|polls?|elections?|casteism|law and order|housing|wife)\b", re.I)


class GdeltError(Exception):
    pass


def publisher_of(url: str) -> str | None:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    return PUBLISHERS.get(host)


def clean_title(title: str) -> str:
    return _SUFFIX.sub("", re.sub(r"\s+", " ", title)).strip()


def topic_of(url: str, title: str) -> str | None:
    """The site's own section decides first, then words in the headline. None if unclear."""
    path = urlparse(url).path.lower()
    if _SPORTS_URL.search(path):
        return "sports"
    if _FILM_URL.search(path):
        return "entertainment"
    sports, film = bool(_SPORTS.search(title)), bool(_FILM.search(title))
    if sports and film:
        return None
    if sports:
        return None if _NOT_SPORT.search(title) else "sports"
    if film:
        return "entertainment"
    if _NEWS_URL.search(path) or publisher_of(url) in {"IANS", "OrissaPost", "The Siasat Daily"}:
        return "current_affairs"
    return None


def join_windows(rows: list[dict]) -> tuple[str, float]:
    """Rebuild one article. Returns the text and the share of its windows that were used.

    Each row is a word with up to seven words either side. The windows run in a circle, from
    the last words back to the first, so we follow the circle and cut it where the position
    number falls from the end (90) to the start (0).
    """
    windows = [(row["pre"].split(), row["ngram"], row["post"].split(), row["pos"]) for row in rows]
    after: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for i, (pre, *_rest) in enumerate(windows):
        after[tuple(pre[-4:])].append(i)
    unused = set(range(len(windows)))

    def follow(context: list[str], expected: str | None) -> int | None:
        options = [i for i in after.get(tuple(context[-4:]), ()) if i in unused]
        if not options:
            return None
        return max(options, key=lambda i: (windows[i][1] == expected, sum(a == b for a, b in zip(reversed(windows[i][0]), reversed(context))), -i))

    start = min(unused, key=lambda i: (abs(windows[i][3] - 40), i))
    pre, word, post, position = windows[start]
    unused.discard(start)
    context, circle = [*pre, word], [(word, position)]
    while True:
        skipped: list[str] = []  # lone punctuation has no window of its own
        upcoming = list(post)
        found = follow(context, upcoming[0] if upcoming else None)
        while found is None and upcoming:
            skipped.append(upcoming.pop(0))
            found = follow([*context, *skipped], upcoming[0] if upcoming else None)
        if found is None:
            break
        _, word, post, position = windows[found]
        unused.discard(found)
        context = [*context, *skipped, word][-12:]
        circle += [(w, -1) for w in skipped] + [(word, position)]
    cut, previous = 0, circle[-1][1]
    for i, (_, position) in enumerate(circle):
        if position == 0 and previous >= 80:
            cut = i
            break
        if position >= 0:
            previous = position
    text = " ".join(w for w, _ in circle[cut:] + circle[:cut])
    return re.sub(r"\s*\u00c2\s*", " ", text).strip(), 1 - len(unused) / len(windows)


def _get(url: str, timeout: int = 90) -> bytes | None:
    """The file, or None if GDELT has none for that minute (common)."""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            reason: Exception = error
        except (http.client.HTTPException, OSError) as error:  # includes timeouts and broken downloads
            reason = error
        time.sleep(2 ** attempt)
    raise GdeltError(f"could not download {url}: {reason}")


def parse_listing(stamp: str, data: bytes, start: datetime, end: datetime) -> list[dict]:
    """The Indian articles in one minute's list that were published inside the day."""
    seen, kept = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=timezone.utc), []
    for line in gzip.decompress(data).split(b"\n"):  # not splitlines: headlines can hold odd line breaks
        if not line.strip():
            continue
        item = json.loads(line.decode("utf-8", "replace"))
        if item.get("lang") != "en" or not publisher_of(item["url"]):
            continue
        published = datetime.fromisoformat(item["date"].replace("Z", "+00:00"))
        # With no publish time GDELT repeats the minute it saw the page. A time in the future is a mistake.
        if published.replace(second=0, microsecond=0) >= seen or not start <= published < end:
            continue
        title = clean_title(item.get("title") or "")
        topic = topic_of(item["url"], title)
        if topic and title:
            kept.append({"stamp": stamp, "url": item["url"], "title": title, "published": published.isoformat(), "topic": topic})
    return kept


def choose_files(listing: list[dict]) -> list[str]:
    """Few files, many useful articles. The scarcest topic counts for most."""
    per_file: dict[str, Counter] = defaultdict(Counter)
    for item in listing:
        per_file[item["stamp"]][item["topic"]] += 1
    total = Counter(item["topic"] for item in listing)
    goal = {topic: min(wanted * SPARE, total[topic]) for topic, wanted in WANTED.items()}
    have: Counter = Counter()
    chosen: list[str] = []

    def gain(stamp: str) -> float:
        return sum(PRIORITY.get(t, 1) * min(per_file[stamp][t], max(0.0, goal[t] - have[t])) / goal[t] for t in goal if goal[t])

    while len(chosen) < MAX_FILES:
        best = max((s for s in sorted(per_file) if s not in chosen), key=gain, default=None)
        if best is None or gain(best) <= 0:
            break
        chosen.append(best)
        have.update(per_file[best])
    return chosen


def read_texts(stamp: str, urls: list[str]) -> dict[str, tuple[str, float]]:
    data = _get(f"{BASE}/webngrams/{stamp}00.webngrams.json.gz", timeout=300)
    if data is None:
        return {}
    wanted, rows = set(urls), defaultdict(list)
    for line in gzip.decompress(data).split(b"\n"):
        if b'"url"' not in line:
            continue
        url = line[line.rfind(b'"url"') + 5:].split(b'"')[1].decode("utf-8", "replace").replace("\\/", "/")
        if url in wanted:
            rows[url].append(json.loads(line))
    return {url: join_windows(found) for url, found in rows.items()}


class Gdelt:
    name = "gdelt"

    def __init__(self, root: Path = Path(".")) -> None:
        self.cache = root / CACHE

    def _cached(self, name: str, make) -> object:
        path = self.cache / name
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        value = make()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
        return value

    def _list_day(self, day: date) -> list[dict]:
        start, end = day_bounds(day)
        # Articles are usually seen within two hours, so look a little past midnight if it exists.
        last = min(end + timedelta(hours=3), datetime.now(timezone.utc))
        minutes = [start + timedelta(minutes=m) for m in range(int((last - start).total_seconds() // 60))]
        stamps = [f"{m:%Y%m%d%H%M}" for m in minutes if m.minute % 15 in (1, 2)]  # the minutes GDELT normally fills

        def one(stamp: str) -> list[dict]:
            data = _get(f"{BASE}/gal/{stamp}00.gal.json.gz")
            return parse_listing(stamp, data, start, end) if data else []

        with ThreadPoolExecutor(6) as pool:
            found = [item for items in pool.map(one, stamps) for item in items]
        unique: dict[str, dict] = {}
        for item in found:
            unique.setdefault(item["url"], item)
        return list(unique.values())

    def articles(self, day: date) -> dict[str, list[RawArticle]]:
        listing = self._cached(f"{day}/listing.json", lambda: self._list_day(day))
        listing = [item | {"topic": topic} for item in listing if (topic := topic_of(item["url"], item["title"]))]
        chosen = choose_files(listing)
        by_file = {stamp: [item["url"] for item in listing if item["stamp"] == stamp] for stamp in chosen}
        missing = [s for s in chosen if not (self.cache / f"{day}/{s}.json").exists()]
        if missing:
            with ProcessPoolExecutor(3) as pool:
                jobs = {s: pool.submit(read_texts, s, by_file[s]) for s in missing}
                for stamp, job in jobs.items():
                    self._cached(f"{day}/{stamp}.json", job.result)
        out: dict[str, list[RawArticle]] = {topic: [] for topic in WANTED}
        for stamp in chosen:
            texts = self._cached(f"{day}/{stamp}.json", dict)
            for item in listing:
                if item["stamp"] == stamp and item["url"] in texts:
                    text, coverage = texts[item["url"]]
                    out[item["topic"]].append(RawArticle(
                        id=item["url"], title=item["title"], url=item["url"], publisher=publisher_of(item["url"]) or "",
                        published_at=datetime.fromisoformat(item["published"]), text=text if coverage >= MIN_COVERAGE else "",
                    ))
        return out
