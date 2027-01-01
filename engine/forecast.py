"""Forecast how a persona's game will go, including the give-up rule and crossing letters."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from engine.difficulty import WordInfo, features, solve_probability
from engine.models import MISS_LIMITS


@dataclass(frozen=True)
class Forecast:
    distribution: tuple[float, ...]  # chance of solving exactly 0..8 words
    expected: float
    on_target: float  # chance of solving 5 or 6
    gives_up: float


def play_order(weights: list[float], words: list[WordInfo], persona: str) -> list[WordInfo]:
    """Assume the persona takes the words easiest first, as people do."""
    return sorted(words, key=lambda w: (-solve_probability(weights, features(w, persona, 0.0)), w.id))


def revealed_fraction(word: WordInfo, solved: list[WordInfo]) -> float:
    shown = {cell for other in solved for cell in other.cells}
    return sum(cell in shown for cell in word.cells) / len(word.cells)


def forecast(weights: list[float], words: list[WordInfo], persona: str) -> Forecast:
    """Exact for the assumed order: follows every path of hits and misses.

    The state is which words are solved (that decides which letters show) and the
    current run of misses (that decides giving up).
    """
    limit = MISS_LIMITS[persona]
    order = play_order(weights, words, persona)
    states: dict[tuple[int, int], float] = {(0, 0): 1.0}
    for i, word in enumerate(order):
        nxt: dict[tuple[int, int], float] = defaultdict(float)
        for (mask, streak), mass in states.items():
            if streak >= limit:
                nxt[mask, streak] += mass
                continue
            solved = [order[j] for j in range(i) if mask >> j & 1]
            p = solve_probability(weights, features(word, persona, revealed_fraction(word, solved)))
            nxt[mask | 1 << i, 0] += mass * p
            nxt[mask, streak + 1] += mass * (1 - p)
        states = nxt
    distribution = [0.0] * (len(order) + 1)
    gives_up = 0.0
    for (mask, streak), mass in states.items():
        distribution[bin(mask).count("1")] += mass
        if streak >= limit:
            gives_up += mass
    return Forecast(
        distribution=tuple(distribution),
        expected=sum(k * m for k, m in enumerate(distribution)),
        on_target=distribution[5] + distribution[6],
        gives_up=gives_up,
    )


def puzzle_score(weights: list[float], words: list[WordInfo]) -> tuple[float, float]:
    """How good a candidate puzzle looks: the average on-target chance, then the weakest persona's."""
    chances = [forecast(weights, words, persona).on_target for persona in MISS_LIMITS]
    return sum(chances) / len(chances), min(chances)
