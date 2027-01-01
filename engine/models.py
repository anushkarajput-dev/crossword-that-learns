"""Data formats. `Puzzle` matches the assignment's JSON; `PublicPuzzle` is all a player may see."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

SIZE = 9
WORD_COUNT = 8
BLOCK = "#"
# Misses in a row before each persona gives up.
MISS_LIMITS = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}

Direction = Literal["across", "down"]
Topic = Literal["sports", "entertainment", "current_affairs", "other"]
Persona = Literal["sports_fan", "entertainment_fan", "current_affairs_fan"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(_Strict):
    title: str
    url: str
    published_date: str


class Word(_Strict):
    id: str
    direction: Direction
    row: int  # 1-based, from the top
    col: int  # 1-based, from the left
    answer: str
    clue: str
    topic: Topic
    source: Source

    def cells(self) -> list[tuple[int, int]]:
        """The 0-based (row, col) of each letter."""
        dr, dc = (0, 1) if self.direction == "across" else (1, 0)
        return [(self.row - 1 + dr * i, self.col - 1 + dc * i) for i in range(len(self.answer))]


class Attempt(_Strict):
    word: str
    guess: str


class Play(_Strict):
    persona: Persona
    attempts: list[Attempt]
    gave_up: bool
    words_solved: int


class Puzzle(_Strict):
    puzzle_id: str
    news_date: str
    grid: list[str]
    words: list[Word]
    plays: list[Play] = []


class PublicWord(_Strict):
    id: str
    direction: Direction
    row: int
    col: int
    length: int
    clue: str


class PublicPuzzle(_Strict):
    """The puzzle with every answer-bearing field removed: no grid, answers, topics or sources."""

    puzzle_id: str
    words: list[PublicWord]


def to_public(puzzle: Puzzle) -> PublicPuzzle:
    return PublicPuzzle(
        puzzle_id=puzzle.puzzle_id,
        words=[
            PublicWord(id=w.id, direction=w.direction, row=w.row, col=w.col, length=len(w.answer), clue=w.clue)
            for w in puzzle.words
        ],
    )
