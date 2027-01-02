"""The creator: news in, puzzle out.

AI does the language: finding answers, writing clues, checking clues. Plain code does
everything that must be exact: which answers are allowed, the grid, and choosing the
puzzle whose forecast is closest to "every persona solves 5 or 6 of 8".
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import BaseModel, Field

from engine.difficulty import WordInfo, features, solve_probability
from engine.forecast import Forecast, forecast, puzzle_score
from engine.gemini import Client
from engine.grid import Placement, find_runs, render, search_layouts
from engine.learner import Policy
from engine.models import MISS_LIMITS, SIZE, Puzzle, Source, Word
from engine.news.snapshot import Article, Snapshot
from engine.validate import clue_contains_answer, draft_errors

FINDER, WRITER, CHECKER = "gemini-3.1-flash-lite", "gemini-helium", "gemini-3.1-flash-lite"
TOPICS = ("sports", "entertainment", "current_affairs")
TRIES, LAYOUTS, SHORTLIST = 1500, 120, 25  # per word set: grid attempts and grids kept; then grids whose clue styles are tuned
MIN_PER_TOPIC, MAX_TRICKY = 2, 4
MIN_WELL_KNOWN = 3  # every puzzle needs a few words anyone can start from, however strong the players are
STYLES = {1: "direct", 0: "fair", -1: "tricky"}

FIND_SYSTEM = """You choose answers for a small daily news crossword read in India. You get one day's {topic} stories.

Every answer must be a word that a reader would enjoy recognising from the news:
- the surname or best-known name of a public figure, or a team, place, company, brand, film, show, character, event or award;
- or a vivid, particular thing the story is about, such as METRO, TARIFF, GOOGLY or BIOPIC.
Never a general word that could come from any story, such as event, series, stadium, franchise, season, growth, corporate or glamour.

Rules:
- One word, 3 to 9 letters, English letters only, no spaces, hyphens or digits. It must appear in that story exactly as you give it.
- A fact from the story must point to this word and no other.
- Only people known to the public. Never a private person.
- Skip every story about death, suicide, violence, sexual crime, accidents, illness or abuse, whatever the word. This puzzle is for fun.
- Give the topic the story is really about. If it is not sports, entertainment or current affairs, say other."""
FIND_PROMPT = """Make two lists from these {topic} stories.
1. from_headlines: about 8 answers, each a word in its story's headline.
2. only_inside: about 16 answers, each a word in its story's text but in no headline. At least 10 of them should be names that only someone who read the story would think of.
Use as many different stories as you can. Mix short words (3 to 5 letters) with longer ones (6 to 9); short ones matter for building the grid.

{stories}"""

WRITE_SYSTEM = """You write clues for a daily news crossword that people in India do for fun with their tea.

Every clue must be:
- true according to its story, and about that day's news;
- at most 14 words, lively and plain, and complete on its own (never "in this article" or "according to the report");
- pointing to one answer only;
- free of the answer itself, any part or form of it, and any other answer in the same puzzle.
Keep a respectful tone on serious news.

Each clue has a style:
- direct: use the best-known names or numbers from the headline, so anyone who saw the headline can get it;
- fair: describe the main point of the story in your own words, without repeating the headline;
- tricky: point to the answer only through a smaller detail from inside the story. Leave out anything that would let someone who has not read it work the answer out, but keep it fair to someone who has."""

CHECK_SYSTEM = """You check clues for a news crossword before it is published. Judge each clue only against its story.
- supported: every fact in the clue is stated in the story.
- single_answer: a reader of the story would reach this answer and not another word of the same length.
- gives_away: the clue contains the answer, part of it, or another form of it.
- problem: if anything is wrong, one short sentence saying what; otherwise empty."""


class Found(BaseModel):
    answer: str
    story: int = Field(description="The number of the story it comes from")
    topic: Literal["sports", "entertainment", "current_affairs", "other"]
    well_known: bool = Field(description="True if an ordinary adult in India could get this word from general knowledge and a good clue, without today's news (CANADA, MUMBAI, KOHLI). False if they would need this story")


class FoundList(BaseModel):
    from_headlines: list[Found]
    only_inside: list[Found]


class Clue(BaseModel):
    answer: str
    clue: str


class ClueList(BaseModel):
    clues: list[Clue]


class Verdict(BaseModel):
    answer: str
    supported: bool
    single_answer: bool
    gives_away: bool
    problem: str


class VerdictList(BaseModel):
    verdicts: list[Verdict]


class CannotMakePuzzle(Exception):
    pass


@dataclass(frozen=True)
class Candidate:
    answer: str
    article: Article
    in_headline: bool  # in any headline of the day, which every persona sees
    well_known: bool


@dataclass(frozen=True)
class Draft:
    puzzle: Puzzle
    words: dict[str, WordInfo]  # the creator's private notes, by word id
    forecasts: dict[str, Forecast]


def _words_in(text: str) -> set[str]:
    return {w.upper() for w in re.findall(r"[A-Za-z]+", text)}


def _say_no_more(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def find_candidates(snapshot: Snapshot, client: Client) -> list[Candidate]:
    """Ask for possible answers, one topic at a time, then keep only those the news really contains."""
    found: list[Found] = []
    for topic in TOPICS:
        name = topic.replace("_", " ")
        stories = "\n\n".join(f"[{i}] {a.title}\n{_say_no_more(a.text, 1500)}" for i, a in enumerate(snapshot.articles) if a.topic == topic)
        lists = client.ask(FINDER, FIND_SYSTEM.format(topic=name), FIND_PROMPT.format(topic=name, stories=stories), FoundList, "high")
        found += [*lists.only_inside, *lists.from_headlines]
    headline_words = set().union(*(_words_in(a.title) for a in snapshot.articles))
    kept: dict[str, Candidate] = {}
    for item in found:
        answer = item.answer.strip().upper()
        if not re.fullmatch(rf"[A-Z]{{3,{SIZE}}}", answer) or not 0 <= item.story < len(snapshot.articles):
            continue
        article = snapshot.articles[item.story]
        if item.topic != article.topic or answer not in _words_in(f"{article.title} {article.text}"):
            continue
        kept.setdefault(answer, Candidate(answer, article, answer in headline_words, item.well_known))
    return list(kept.values())


def _infos(layout: list[Placement], pool: dict[str, Candidate]) -> list[WordInfo]:
    ids = {(d, r, c): word_id for word_id, (d, r, c, _) in find_runs(render(layout)).items()}
    return [
        WordInfo(ids[p.direction, p.row + 1, p.col + 1], len(p.answer), pool[p.answer].article.topic,
                 pool[p.answer].in_headline, 0, tuple(p.cells()), pool[p.answer].well_known)
        for p in layout
    ]


def _balanced(layout: list[Placement], pool: dict[str, Candidate]) -> bool:
    used = [pool[p.answer].article for p in layout]
    if sum(pool[p.answer].well_known for p in layout) < MIN_WELL_KNOWN:
        return False
    return len({a.id for a in used}) == len(used) and all(sum(a.topic == t for a in used) >= MIN_PER_TOPIC for t in TOPICS)


def _tune_styles(weights: list[float], infos: list[WordInfo]) -> tuple[tuple[float, float], list[WordInfo]]:
    """Choose how direct each clue should be, one word at a time, while the forecast keeps improving."""
    best, score = list(infos), puzzle_score(weights, infos)
    improved = True
    while improved:
        improved = False
        for i in range(len(best)):
            for style in STYLES:
                if style == best[i].directness:
                    continue
                trial = best[:i] + [replace(best[i], directness=style)] + best[i + 1:]
                if sum(w.directness == -1 for w in trial) > MAX_TRICKY:
                    continue
                new = puzzle_score(weights, trial)
                if new > score:
                    best, score, improved = trial, new, True
    return score, best


def word_sets(pool: dict[str, Candidate], weights: list[float]) -> list[list[str]]:
    """Everything, then the same words without the easiest and without the hardest, as the policy sees them.

    Grids built at random are mostly average. Searching easy, mixed and hard sets separately
    gives the forecast a real choice, so what was learned can change the puzzle.
    """
    def ease(answer: str) -> float:
        c = pool[answer]
        word = WordInfo("", len(answer), c.article.topic, c.in_headline, 0, (), c.well_known)
        return sum(solve_probability(weights, features(word, persona, 0.3)) for persona in MISS_LIMITS)

    ranked = {t: sorted((a for a in pool if pool[a].article.topic == t), key=lambda a: (ease(a), a)) for t in TOPICS}
    sets = [sorted(pool)]
    for share in (0.5, 0.7):
        sets.append(sorted(a for words in ranked.values() for a in words[:math.ceil(len(words) * share)]))  # harder words
    sets.append(sorted(a for words in ranked.values() for a in words[len(words) // 3:]))  # easier words
    return sets


def choose_layouts(pool: dict[str, Candidate], weights: list[float], rng: random.Random) -> list[tuple[list[Placement], list[WordInfo]]]:
    """Build many grids in code, forecast each, and return the best few with clue styles chosen."""
    found = [x for words in word_sets(pool, weights) for x in search_layouts(words, rng, attempts=TRIES, limit=LAYOUTS)]
    layouts = [x for x in found if _balanced(x, pool)]
    scored = sorted(((puzzle_score(weights, _infos(x, pool)), i) for i, x in enumerate(layouts)), reverse=True)
    tuned = []
    for _, i in scored[:SHORTLIST]:
        score, infos = _tune_styles(weights, _infos(layouts[i], pool))
        tuned.append((score, -i, layouts[i], infos))
    tuned.sort(key=lambda t: t[:2], reverse=True)
    return [(layout, infos) for _, _, layout, infos in tuned]


def _brief(article: Article, answer: str) -> str:
    return f"ANSWER: {answer} ({len(answer)} letters)\nHEADLINE: {article.title}\nSTORY: {_say_no_more(article.text, 2500)}"


def clue_fault(clue: str, answer: str, others: list[str]) -> str:
    """Faults that code can see for itself. Empty if none."""
    if not clue.strip():
        return "there is no clue"
    if clue_contains_answer(clue, answer):
        return "the clue contains the answer"
    if len(answer) >= 5 and any(w.startswith(answer[:5]) for w in _words_in(clue)):
        return "the clue contains a form of the answer"
    for other in others:
        if other in _words_in(clue):
            return f"the clue gives away another answer, {other}"
    return "" if len(clue.split()) <= 16 else "the clue is longer than 14 words"


def write_clues(styles: dict[str, int], pool: dict[str, Candidate], client: Client) -> tuple[dict[str, str], dict[str, str]]:
    """Write, check, and rewrite what fails, twice at most. Returns the clues and any faults left."""
    clues: dict[str, str] = {}
    faults = {answer: "" for answer in styles}
    for _ in range(3):
        todo = sorted(faults)
        asks = []
        for answer in todo:
            text = f"{_brief(pool[answer].article, answer)}\nSTYLE: {STYLES[styles[answer]]}"
            if faults[answer]:
                text += f"\nYOUR LAST CLUE: {clues.get(answer, '')}\nWHAT WAS WRONG: {faults[answer]}"
            asks.append(text)
        prompt = f"All answers in this puzzle: {', '.join(sorted(styles))}\n\nWrite one clue for each of these {len(todo)}.\n\n" + "\n\n".join(asks)
        written = client.ask(WRITER, WRITE_SYSTEM, prompt, ClueList, "medium")
        clues |= {c.answer.strip().upper(): c.clue.strip() for c in written.clues if c.answer.strip().upper() in todo}
        faults = {a: f for a in todo if (f := clue_fault(clues.get(a, ""), a, [o for o in styles if o != a]))}
        to_check = [a for a in todo if a not in faults]
        if to_check:
            listing = "\n\n".join(f"{_brief(pool[a].article, a)}\nCLUE: {clues[a]}" for a in to_check)
            verdicts = {v.answer.strip().upper(): v for v in client.ask(CHECKER, CHECK_SYSTEM, listing, VerdictList, "medium").verdicts}
            for answer in to_check:
                v = verdicts.get(answer)
                if v is None or not v.supported or not v.single_answer or v.gives_away:
                    faults[answer] = (v.problem if v else "") or "it could not be confirmed from the story"
        if not faults:
            break
    return clues, faults


def make_puzzle(snapshot: Snapshot, policy: Policy, client: Client, puzzle_id: str) -> Draft:
    """Everything the creator does for one day. The forecast is fixed here, before anyone plays."""
    pool = {c.answer: c for c in find_candidates(snapshot, client)}
    weights = policy.weight_list()
    for _ in range(4):
        options = choose_layouts(pool, weights, random.Random(f"{snapshot.news_date}"))
        if not options:
            raise CannotMakePuzzle(f"{snapshot.news_date}: no balanced grid from {len(pool)} possible answers")
        layout, infos = options[0]
        by_id = {info.id: info for info in infos}
        runs = find_runs(render(layout))
        clues, faults = write_clues({runs[i][3]: info.directness for i, info in by_id.items()}, pool, client)
        if not faults:
            break
        for answer in faults:  # no honest clue for this word today, so leave it out and choose again
            del pool[answer]
    else:
        raise CannotMakePuzzle(f"{snapshot.news_date}: clues kept failing their checks")
    words = []
    for word_id, (direction, row, col, answer) in runs.items():
        article = pool[answer].article
        words.append(Word(
            id=word_id, direction=direction, row=row, col=col, answer=answer, clue=clues[answer], topic=article.topic,
            source=Source(title=article.title, url=article.url, published_date=snapshot.news_date),
        ))
    puzzle = Puzzle(puzzle_id=puzzle_id, news_date=snapshot.news_date, grid=render(layout), words=words)
    if errors := draft_errors(puzzle):
        raise CannotMakePuzzle(f"{snapshot.news_date}: {errors}")
    return Draft(puzzle, by_id, {persona: forecast(weights, infos, persona) for persona in MISS_LIMITS})
