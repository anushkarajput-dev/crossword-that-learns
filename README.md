# crossword-that-learns

A creator agent turns one day's Indian news into a 9×9 crossword of 8 crossing words. Three
reader personas (a sports fan, an entertainment fan and a current affairs fan) play it. The
creator studies how they played and adjusts itself, aiming for each persona to solve 5 or 6
of the 8 words: not too easy, not too hard.

- **What it learned, round by round:** `improvement-log.md`, written by the code
- **Is the improvement real?** `runs/compare/report.md`, the creator before and after learning on the same unseen days
- **The puzzles:** `finals/`
- **The first attempt, which fell short, and why:** [runs/attempt-1](runs/attempt-1/README.md)
- **How it works:** [docs/architecture.md](docs/architecture.md)

**Play the puzzles:** https://anushkarajput-dev.github.io/crossword-that-learns/

**Status, 2 January 2027:** the five learning rounds and two of the three final puzzles are
done. The third final and the before-and-after report are added on 3 January.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and a free [Gemini API key](https://aistudio.google.com/apikey).

```
uv sync
echo "GEMINI_API_KEY=your-key" > .env

uv run python -m engine.cli collect    # download and freeze each day of news (about 5 minutes a day)
uv run python -m engine.cli learn      # five rounds on five days, no hand edits in between
uv run python -m engine.cli compare    # before against after, on four other days
uv run python -m engine.cli final      # three puzzles from three more days
```

Every model answer is saved, so if a run stops (a daily limit, a lost connection), the same
command carries on from where it was. Forecasts are saved before the first guess and cannot
be changed afterwards.

## How it learns

1. **Forecast.** For each word and persona the creator estimates the chance of a solve from a
   few simple facts: is the word in a headline, does this persona read that topic in full, is
   the word well known, how direct is the clue, how long is it, how many letters do crossing
   words give. From that it works out the chance of 5 or 6 solves, give-up rule included.
2. **Choose.** Code builds hundreds of grids and keeps the one with the best forecast.
3. **Play.** The personas play. The player never changes and never sees an answer.
4. **Learn.** The creator compares each guess with its forecast and refits how much each fact
   matters (logistic regression with a prior, always refitted on every guess so far).

We chose which facts it looks at. It learns how much each one matters. Nothing else changes
between rounds.

## Who does what

| Job | Done by |
|---|---|
| Find possible answers, check clues | Gemini 3.1 Flash-Lite |
| Write clues | Gemini Helium |
| Play, as all three personas | Gemini 3.5 Flash-Lite |
| Grid, scoring, give-up rule, forecasts, learning, all rule checks | Plain Python |

## News

The news comes from the [GDELT Project](https://www.gdeltproject.org/), which is free for any
use with this credit and link. It publishes articles as short overlapping pieces of text;
`engine/news/gdelt.py` joins them back together. Only English articles from 18 Indian
publishers that state their own publish time are used, and a day runs from midnight to
midnight in India.

Article text belongs to its publishers. It stays in `data/raw/` on the computer that ran this
and is never committed. `data/manifests/` holds the headlines, links, times and a hash of each
text. GDELT carries little sport, so the sports fan
often has fewer stories than the other two.

## Tests

```
uv run pytest
uv run python check_puzzle.py finals/final-1.json
```

`check_puzzle.py` and `sample_puzzle.json` were supplied with the assignment and are unchanged.
