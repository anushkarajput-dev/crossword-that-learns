"""The referee holds the answers, marks each guess and applies the give-up rule.

One attempt per word. A correct guess leaves its letters on the board for crossing words;
a wrong or blank guess is a miss. The game ends when the persona reaches its limit of
misses in a row, or has tried every word.
"""
from __future__ import annotations

import re

from engine.models import MISS_LIMITS, Attempt, Play, Puzzle


def normalize_guess(raw: str) -> str:
    """Capital letters only. Done once, before scoring, so the saved guess is the scored guess."""
    return re.sub(r"[^A-Z]", "", raw.upper())


class Game:
    def __init__(self, puzzle: Puzzle, persona: str) -> None:
        self.persona = persona
        self.limit = MISS_LIMITS[persona]
        self._words = {w.id: w for w in puzzle.words}
        self.attempts: list[Attempt] = []
        self.solved: set[str] = set()
        self.streak = 0

    @property
    def gave_up(self) -> bool:
        return self.streak >= self.limit

    @property
    def over(self) -> bool:
        return self.gave_up or not self.remaining()

    def remaining(self) -> list[str]:
        tried = {a.word for a in self.attempts}
        return [word_id for word_id in self._words if word_id not in tried]

    def pattern(self, word_id: str) -> str:
        """What the player can see of a word: letters from solved crossing words, '.' elsewhere."""
        revealed = {cell for solved_id in self.solved for cell in self._words[solved_id].cells()}
        word = self._words[word_id]
        return "".join(ch if cell in revealed else "." for cell, ch in zip(word.cells(), word.answer))

    def submit(self, word_id: str, raw_guess: str) -> bool:
        if self.over:
            raise ValueError("the game is over")
        if word_id not in self._words:
            raise ValueError(f"unknown word {word_id}")
        if word_id not in self.remaining():
            raise ValueError(f"{word_id} was already tried")
        guess = normalize_guess(raw_guess)
        self.attempts.append(Attempt(word=word_id, guess=guess))
        correct = guess == self._words[word_id].answer
        if correct:
            self.solved.add(word_id)
            self.streak = 0
        else:
            self.streak += 1
        return correct

    def result(self) -> Play:
        if not self.over:
            raise ValueError("the game is still running")
        return Play(persona=self.persona, attempts=list(self.attempts), gave_up=self.gave_up, words_solved=len(self.solved))
