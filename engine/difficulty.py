"""The creator's difficulty model: the chance that a persona solves a word.

A small logistic model. We choose what it looks at (the features); it learns how much
each one matters (the weights) from how the personas actually played.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

FEATURES = ["baseline", "in_headline", "reads_topic", "clue_directness", "length", "letters_revealed", "well_known"]

# Starting beliefs, fixed before any round is played. With all features at zero a persona
# solves about 1 word in 5; a headline or their own topic each lift that to about 3 in 5.
PRIOR_MEAN = [-1.5, 2.0, 2.0, 0.5, 0.0, 2.0, 1.0]
# How firmly each belief is held. Larger means the model moves faster on new evidence.
PRIOR_SD = [1.0, 1.0, 1.0, 0.5, 0.3, 1.0, 1.0]

PERSONA_TOPIC = {"sports_fan": "sports", "entertainment_fan": "entertainment", "current_affairs_fan": "current_affairs"}


@dataclass(frozen=True)
class WordInfo:
    """What the creator knows about a word when it forecasts. Never shown to the player."""

    id: str
    length: int
    topic: str
    in_headline: bool  # the answer appears in a headline, which every persona reads
    directness: int  # -1 tricky, 0 fair, 1 direct: how closely the clue echoes the headline
    cells: tuple[tuple[int, int], ...]
    well_known: bool = False  # could be guessed from general knowledge, without the news


def features(word: WordInfo, persona: str, revealed_fraction: float) -> list[float]:
    return [
        1.0,
        1.0 if word.in_headline else 0.0,
        1.0 if PERSONA_TOPIC[persona] == word.topic else 0.0,
        float(word.directness),
        (word.length - 6) / 2,
        revealed_fraction,
        1.0 if word.well_known else 0.0,
    ]


def solve_probability(weights: list[float], x: list[float]) -> float:
    z = sum(w * v for w, v in zip(weights, x))
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def fit(rows: list[list[float]], solved: list[bool], prior_mean: list[float], prior_sd: list[float]) -> list[float]:
    """The weights that best explain the attempts while staying near the starting beliefs.

    Logistic regression with a Gaussian prior (a MAP estimate), solved by Newton's method.
    Always refit from the original prior on every attempt so far, so no attempt counts twice.
    """
    mean, var = np.array(prior_mean, float), np.array(prior_sd, float) ** 2
    if not rows:
        return [float(v) for v in mean]
    X, y, w = np.array(rows, float), np.array(solved, float), mean.copy()
    for _ in range(50):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
        gradient = X.T @ (y - p) - (w - mean) / var
        hessian = (X.T * (p * (1 - p))) @ X + np.diag(1 / var)
        step = np.linalg.solve(hessian, gradient)
        w = w + step
        if np.abs(step).max() < 1e-10:
            break
    return [float(v) for v in w]
