# crossword-that-learns

A creator agent turns one day's news into a 9×9 crossword of 8 crossing words. Three reader
personas (a sports fan, an entertainment fan and a current affairs fan) play it. The creator
then studies how they played and adjusts itself, with the aim that each persona solves
5 or 6 of the 8 words.

**Status: work in progress.** Built so far:

- the puzzle format and a strict rule checker (`engine/models.py`, `engine/validate.py`)
- the referee, which marks guesses and applies each persona's give-up rule (`engine/referee.py`)
- the grid builder, which places the words in plain code (`engine/grid.py`)
- the difficulty model and forecaster, which predict each persona's score, give-up rule included (`engine/difficulty.py`, `engine/forecast.py`)
- the learner, which refits the model on real attempts and writes the improvement log (`engine/learner.py`)
- the news collector, which freezes one Indian calendar day of news and decides what each persona may read (`engine/news/`)

The learner has only been tested against made-up players with hidden abilities, and the
collector only against made-up articles. Still to come: the clue writer, the real player and
the command that runs the rounds.
See [docs/architecture.md](docs/architecture.md) for the design.

## Run the tests

Needs [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest
uv run python check_puzzle.py sample_puzzle.json
```

`check_puzzle.py` and `sample_puzzle.json` were supplied with the assignment and are unchanged.

## Collect a day of news

Needs a [NewsAPI.ai](https://newsapi.ai) key, which covers the last 30 days on its free plan.

```
export NEWSAPI_AI_KEY=...
uv run python -m engine.cli collect 2026-12-16
```

Article text is saved in `data/raw/`, which is never committed. Only headlines, links, dates
and a hash of each text go into `data/manifests/`.
