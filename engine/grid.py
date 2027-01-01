"""Grid logic in plain code: reading a grid's words, and placing 8 crossing words on 9x9."""
from __future__ import annotations

import random
from dataclasses import dataclass

from engine.models import BLOCK, SIZE, WORD_COUNT

Run = tuple[str, int, int, str]  # direction, row, col (1-based), letters


def _at(grid: list[str], r: int, c: int) -> str:
    return grid[r][c] if 0 <= r < SIZE and 0 <= c < SIZE else BLOCK


def find_runs(grid: list[str]) -> dict[str, Run]:
    """Every across or down run of 2+ letters, keyed by its standard crossword id such as '3A'.

    Cells are numbered left to right, top to bottom; a cell that starts both an across and
    a down run gives both the same number.
    """
    runs: dict[str, Run] = {}
    number = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if _at(grid, r, c) == BLOCK:
                continue
            starting = []
            for direction, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if _at(grid, r - dr, c - dc) == BLOCK and _at(grid, r + dr, c + dc) != BLOCK:
                    letters, y, x = "", r, c
                    while _at(grid, y, x) != BLOCK:
                        letters += grid[y][x]
                        y, x = y + dr, x + dc
                    starting.append((direction, letters))
            if starting:
                number += 1
                for direction, letters in starting:
                    runs[f"{number}{direction[0].upper()}"] = (direction, r + 1, c + 1, letters)
    return runs


def letter_cells(grid: list[str]) -> set[tuple[int, int]]:
    return {(r, c) for r in range(SIZE) for c in range(SIZE) if grid[r][c] != BLOCK}


def run_cells(runs: dict[str, Run]) -> set[tuple[int, int]]:
    cells = set()
    for direction, row, col, letters in runs.values():
        dr, dc = (0, 1) if direction == "across" else (1, 0)
        cells |= {(row - 1 + dr * i, col - 1 + dc * i) for i in range(len(letters))}
    return cells


def is_connected(grid: list[str]) -> bool:
    cells = letter_cells(grid)
    if not cells:
        return False
    todo, seen = [next(iter(cells))], set()
    while todo:
        r, c = todo.pop()
        if (r, c) in seen or (r, c) not in cells:
            continue
        seen.add((r, c))
        todo += [(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)]
    return seen == cells


@dataclass(frozen=True)
class Placement:
    answer: str
    row: int  # 0-based
    col: int  # 0-based
    direction: str

    def cells(self) -> list[tuple[int, int]]:
        dr, dc = (0, 1) if self.direction == "across" else (1, 0)
        return [(self.row + dr * i, self.col + dc * i) for i in range(len(self.answer))]


def render(placements: list[Placement]) -> list[str]:
    rows = [[BLOCK] * SIZE for _ in range(SIZE)]
    for p in placements:
        for (r, c), letter in zip(p.cells(), p.answer):
            rows[r][c] = letter
    return ["".join(row) for row in rows]


def layout_errors(placements: list[Placement]) -> list[str]:
    """Check a layout by rebuilding its words from the finished grid, independently of the builder."""
    for p in placements:
        if any(not (0 <= r < SIZE and 0 <= c < SIZE) for r, c in p.cells()):
            return [f"{p.answer} is off the board"]
    grid = render(placements)
    errors = []
    found = sorted((d, r, c, w) for d, r, c, w in find_runs(grid).values())
    wanted = sorted((p.direction, p.row + 1, p.col + 1, p.answer) for p in placements)
    if found != wanted:
        errors.append("the grid's words differ from the words placed")
    if len(placements) != WORD_COUNT:
        errors.append(f"need exactly {WORD_COUNT} words")
    if len({p.answer for p in placements}) != len(placements):
        errors.append("duplicate answer")
    if not is_connected(grid):
        errors.append("words are not all connected")
    return errors


def count_crossings(placements: list[Placement]) -> int:
    seen: set[tuple[int, int]] = set()
    shared: set[tuple[int, int]] = set()
    for p in placements:
        for cell in p.cells():
            (shared if cell in seen else seen).add(cell)
    return len(shared)


class _Board:
    def __init__(self) -> None:
        self.letters: dict[tuple[int, int], str] = {}
        self.used = {"across": set(), "down": set()}
        self.placed: list[Placement] = []

    def fit(self, p: Placement) -> int:
        """How many existing letters the word would cross, or -1 if it cannot go there."""
        cells = p.cells()
        if any(not (0 <= r < SIZE and 0 <= c < SIZE) for r, c in cells):
            return -1
        dr, dc = (0, 1) if p.direction == "across" else (1, 0)
        before = (cells[0][0] - dr, cells[0][1] - dc)
        after = (cells[-1][0] + dr, cells[-1][1] + dc)
        if before in self.letters or after in self.letters:
            return -1
        crossings = 0
        for (r, c), letter in zip(cells, p.answer):
            existing = self.letters.get((r, c))
            if existing is not None:
                if existing != letter or (r, c) in self.used[p.direction]:
                    return -1
                crossings += 1
            elif (r + dc, c + dr) in self.letters or (r - dc, c - dr) in self.letters:
                return -1  # would touch another word side by side and form an extra run
        return crossings

    def put(self, p: Placement) -> None:
        for cell, letter in zip(p.cells(), p.answer):
            self.letters[cell] = letter
            self.used[p.direction].add(cell)
        self.placed.append(p)


def build_layout(pool: list[str], rng: random.Random) -> list[Placement] | None:
    """One randomised attempt to place exactly 8 words from the pool. None if it gets stuck."""
    words = [w for w in dict.fromkeys(pool) if 3 <= len(w) <= SIZE]
    if len(words) < WORD_COUNT:
        return None
    rng.shuffle(words)
    words.sort(key=lambda w: -len(w) + rng.random() * 4)  # longer words first, loosely
    board = _Board()
    first, direction = words[0], rng.choice(["across", "down"])
    along, across = rng.randint(0, SIZE - len(first)), rng.randint(1, SIZE - 2)
    row, col = (across, along) if direction == "across" else (along, across)
    board.put(Placement(first, row, col, direction))
    waiting, progress = words[1:], True
    while progress and len(board.placed) < WORD_COUNT:
        progress = False
        for word in list(waiting):  # a word that did not fit earlier may fit once the grid has grown
            if len(board.placed) == WORD_COUNT:
                break
            options = []
            for d in ("across", "down"):
                for r in range(SIZE):
                    for c in range(SIZE):
                        p = Placement(word, r, c, d)
                        crossings = board.fit(p)
                        if crossings >= 1:
                            options.append((crossings + rng.random() * 0.5, p))
            if options:
                board.put(max(options, key=lambda o: o[0])[1])
                waiting.remove(word)
                progress = True
    if len(board.placed) != WORD_COUNT or layout_errors(board.placed):
        return None
    return board.placed


def search_layouts(
    pool: list[str], rng: random.Random, attempts: int = 2000, limit: int | None = None
) -> list[list[Placement]]:
    """Distinct valid layouts found within a fixed number of attempts.

    One attempt succeeds only about 1 time in 15 on a 9x9 board, so the search leans on
    many cheap attempts. `limit` stops early once that many layouts are found.
    """
    found: dict[tuple, list[Placement]] = {}
    for _ in range(attempts):
        layout = build_layout(pool, rng)
        if layout:
            found.setdefault(tuple(render(layout)), layout)
            if limit is not None and len(found) >= limit:
                break
    return list(found.values())
