"""Our own rule checker. Stricter than the supplied check_puzzle.py, which stays the final gate."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlparse

from engine.grid import find_runs, is_connected, letter_cells, run_cells
from engine.models import MISS_LIMITS, SIZE, WORD_COUNT, Puzzle


def clue_contains_answer(clue: str, answer: str) -> bool:
    """The same test the supplied checker uses: letters only, lower case, whole answer as a substring."""
    return answer.lower() in re.sub(r"[^a-z]", "", clue.lower())


def draft_errors(puzzle: Puzzle) -> list[str]:
    """Everything that can be checked before anyone plays."""
    errors: list[str] = []
    grid = puzzle.grid
    if len(grid) != SIZE or any(len(row) != SIZE or not re.fullmatch(r"[A-Z#]+", row) for row in grid):
        return ["grid must be 9 strings of 9 characters, A-Z or #"]
    try:
        date.fromisoformat(puzzle.news_date)
    except ValueError:
        errors.append("news_date is not a valid date")
    if not puzzle.puzzle_id:
        errors.append("puzzle_id is empty")

    words = {w.id: w for w in puzzle.words}
    if len(puzzle.words) != WORD_COUNT or len(words) != WORD_COUNT:
        errors.append(f"need exactly {WORD_COUNT} words with unique ids")
    if len({w.answer for w in puzzle.words}) != len(puzzle.words):
        errors.append("duplicate answer")

    runs = find_runs(grid)
    listed = {k: (w.direction, w.row, w.col, w.answer) for k, w in words.items()}
    for key in sorted(runs.keys() | listed.keys()):
        if runs.get(key) != listed.get(key):
            errors.append(f"{key}: grid has {runs.get(key)}, words has {listed.get(key)}")
    if letter_cells(grid) != run_cells(runs):
        errors.append("a letter belongs to no word")
    if not is_connected(grid):
        errors.append("words are not all connected")

    for key, w in words.items():
        if not re.fullmatch(r"[A-Z]{3,}", w.answer):
            errors.append(f"{key}: answer must be 3 or more capital letters")
        if not w.clue.strip():
            errors.append(f"{key}: clue is empty")
        elif clue_contains_answer(w.clue, w.answer):
            errors.append(f"{key}: clue contains the answer")
        url = urlparse(w.source.url)
        if url.scheme not in ("http", "https") or "." not in url.netloc:
            errors.append(f"{key}: bad source url")
        if not w.source.title.strip():
            errors.append(f"{key}: source title is empty")
        if w.source.published_date != puzzle.news_date:
            errors.append(f"{key}: source is not from news_date")
    return errors


def play_errors(puzzle: Puzzle) -> list[str]:
    """Replay every recorded game from its attempts and compare with what was saved."""
    errors: list[str] = []
    answers = {w.id: w.answer for w in puzzle.words}
    if sorted(p.persona for p in puzzle.plays) != sorted(MISS_LIMITS):
        errors.append("need one play per persona")
    for play in puzzle.plays:
        who, limit = play.persona, MISS_LIMITS[play.persona]
        streak, solved, tried = 0, set(), set()
        for attempt in play.attempts:
            if attempt.word not in answers:
                errors.append(f"{who}: unknown word {attempt.word}")
                continue
            if streak >= limit:
                errors.append(f"{who}: kept playing after giving up")
                break
            if attempt.word in tried:
                errors.append(f"{who}: tried {attempt.word} twice")
            tried.add(attempt.word)
            if not re.fullmatch(r"[A-Z]*", attempt.guess):
                errors.append(f"{who}: guess for {attempt.word} is not capital letters")
            if attempt.guess == answers[attempt.word]:
                solved.add(attempt.word)
                streak = 0
            else:
                streak += 1
        gave_up = streak >= limit
        if play.gave_up != gave_up:
            errors.append(f"{who}: gave_up does not match attempts")
        if play.words_solved != len(solved):
            errors.append(f"{who}: words_solved should be {len(solved)}")
        if not gave_up and tried != set(answers):
            errors.append(f"{who}: stopped without trying every word or giving up")
    return errors


def submission_errors(puzzle: Puzzle) -> list[str]:
    errors = draft_errors(puzzle) + play_errors(puzzle)
    if puzzle.puzzle_id not in ("final-1", "final-2", "final-3"):
        errors.append("puzzle_id must be final-1, final-2 or final-3")
    return errors
