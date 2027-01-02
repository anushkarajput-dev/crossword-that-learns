"""The player: one fixed prompt and one fixed model, used for every persona on every day.

It is given the day's news that its persona reads and the clues. It never sees answers,
topics, sources, forecasts, or any earlier game. Nothing here may change between rounds;
`PLAYER_ID` is written into every log entry to show that it did not.
"""
from __future__ import annotations

import hashlib
import re

from pydantic import BaseModel, Field

from engine.gemini import Client
from engine.models import Play, PublicPuzzle, Puzzle, to_public
from engine.news.snapshot import Reading
from engine.referee import Game, normalize_guess

MODEL = "gemini-3.5-flash-lite"
THINKING = "low"
WHO = {
    "sports_fan": "a sports fan. You read every sports story in full, and only glance at the headlines of other news",
    "entertainment_fan": "a film, TV and music fan. You read every entertainment story in full, and only glance at the headlines of other news",
    "current_affairs_fan": "a current affairs follower. You read politics, business, technology and world news in full, and only glance at the headlines of other news",
}
SYSTEM = """You are {who}. You are solving a small crossword made from one day's news, just after reading that day's news.

Pick ONE clue from the board: the one you feel surest about. Then give your answer for it.
- The answer is a single word with exactly the number of letters shown. A letter on the board is certain; a dot is unknown.
- Use what you read today and what an ordinary person like you would already know.
- If nothing fits, still pick a clue and leave the guess empty. Do not invent a word."""
PLAYER_ID = f"{MODEL}/{THINKING}/" + hashlib.sha256((SYSTEM + repr(sorted(WHO.items()))).encode("utf-8")).hexdigest()[:8]


class Turn(BaseModel):
    clue_id: str = Field(description="The id of the clue you picked, such as 3A")
    guess: str = Field(description="Your one-word answer in capital letters, or empty if you have no answer")


def reading_text(reading: Reading) -> str:
    stories = "\n\n".join(f"### {title}\n{text}" for title, text in reading.full_articles)
    headlines = "\n".join(f"- {title}" for title in reading.headlines)
    return f"STORIES YOU READ IN FULL TODAY\n\n{stories}\n\nOTHER HEADLINES YOU SAW TODAY\n\n{headlines}"


def board_text(public: PublicPuzzle, game: Game) -> str:
    left = set(game.remaining())
    lines = [f"{w.id} ({w.length} letters) {game.pattern(w.id)}  {w.clue}" for w in public.words if w.id in left]
    return "THE BOARD: clues you have not tried yet\n\n" + "\n".join(lines)


def misfit(guess: str, pattern: str) -> str:
    """What anyone could see on the board: a word of the wrong length, or one that clashes with a letter."""
    if guess and len(guess) != len(pattern):
        return f"{guess} has {len(guess)} letters but there are {len(pattern)} squares"
    if any(p != "." and p != g for p, g in zip(pattern, guess)):
        return f"{guess} does not match the letters already there, {pattern}"
    return ""


def play(puzzle: Puzzle, persona: str, reading: Reading, client: Client, trial: str) -> tuple[Play, frozenset[str]]:
    """One full game. Also returns words lost to a technical fault, so learning can skip them.

    A guess that cannot go in the squares is handed back, at most twice, as a pencil would.
    This says nothing about whether a fitting guess is right.
    """
    public, game, faults = to_public(puzzle), Game(puzzle, persona), set()
    news, system = reading_text(reading), SYSTEM.format(who=WHO[persona])
    while not game.over:
        left, note, turn = game.remaining(), "", None
        for again in range(3):
            answer = client.ask(MODEL, system, f"{news}\n\n{board_text(public, game)}{note}", Turn, THINKING,
                                tag=f"{trial}/{persona}/{len(game.attempts)}/{again}")
            clue_id, guess = re.sub(r"[^0-9A-Z]", "", answer.clue_id.upper()), normalize_guess(answer.guess)
            if clue_id not in left:
                note = f"\n\n{clue_id or 'That'} is not on the board. Pick one of the clues above."
                continue
            turn = (clue_id, guess)
            problem = misfit(guess, game.pattern(clue_id))
            if not problem:
                break
            note = f"\n\nYou tried {clue_id}, but {problem}. Think again, or leave the guess empty."
        if turn is None:  # it never named a clue on the board
            faults.add(left[0])
            turn = (left[0], "")
        game.submit(*turn)
    return game.result(), frozenset(faults)
