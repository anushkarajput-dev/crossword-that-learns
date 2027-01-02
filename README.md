# crossword-that-learns

A creator agent turns one day's Indian news into a 9×9 crossword of 8 crossing words. Three
reader personas (a sports fan, an entertainment fan and a current affairs fan) play it. The
creator studies how they played and adjusts itself, aiming for each persona to solve 5 or 6
of the 8 words: not too easy, not too hard.

**Play the puzzles:** https://anushkarajput-dev.github.io/crossword-that-learns/

## Results so far

| Learning round | Sports fan | Entertainment fan | Current affairs fan | On target (5 or 6) |
|---|---|---|---|---|
| 1, before any learning | 8 | **6** | 7 | 1 of 3 |
| 2 | **5** | **6** | 7 | 2 of 3 |
| 3 | **6** | 7 | 8 | 1 of 3 |
| 4 | **6** | 4 | **5** | 2 of 3 |
| 5 | **6** | **5** | **5** | 3 of 3 |

Every round uses different news, so this alone does not prove improvement. The fair test gives
the creator before and after learning the same four unseen days. It is running now and will be
in `runs/compare/report.md` on 3 January 2027, with the third final puzzle.

- **What it learned, round by round:** [improvement-log.md](improvement-log.md), written by the code
- **The puzzles:** [finals/](finals)
- **Does it work for other AI players?** [runs/benchmark/report.md](runs/benchmark/report.md), and below
- **The first attempt, which fell short, and why:** [runs/attempt-1](runs/attempt-1/README.md)
- **How it works:** [docs/architecture.md](docs/architecture.md)

## Does the learning work for other AI players?

An extra test, separate from the official run. Other AI models played the same five puzzles with
the same prompt, news and rules. For each one the learner started again from the same first
guesses and learned from that player alone. Then, from the saved games, we worked out the chance
it gave to each word that player tried in rounds 2 to 5, using only earlier rounds and the letters
on the board at that moment. The error is how far those chances were from what happened.

| Player | Average solved | Prediction error, untrained | After learning | Change |
|---|---|---|---|---|
| Gemini 3.5 Flash-Lite (official) | 6.1 of 8 | 0.623 | 0.431 | 31% lower |
| Gemini 3.1 Flash-Lite | 5.9 of 8 | 0.619 | 0.469 | 24% lower |
| Claude Haiku 5.5 | 5.3 of 8 | 0.559 | 0.435 | 22% lower |
| Qwen 3.8 27B | 4.8 of 8 | 0.519 | 0.417 | 20% lower |

**The lessons differ by player.** All four solved 40 of 40 words on their own topic. On words
outside their topic and not in any headline, the official player solved 35 of 64, Gemini 3.1
Flash-Lite 32 of 63, Claude 26 of 64 and Qwen 18 of 62, and the creator learned different settings
for each. Its puzzles followed the official player: Qwen solved 6, 6 and 5 words in round 1, but
3, 4 and 4 in round 5.

**What this does not show.** The puzzles were made for the official player, so this tests whether
the lessons are true for each player, not whether puzzles made for that player would hit the
target. It is also only 15 games per player on the same five puzzles, four of them scored.

**Known fault in the player.** A guess that clashes with letters already on the board is handed
back twice, but a third one is played as it is. This happened to 3 guesses in the extra test (2 by
Claude, 1 by Gemini 3.1 Flash-Lite) and to none in the official games so far. Leaving them out
changes the figures above by less than one percentage point. It is left unfixed on purpose,
because the player must not change during the experiment.

## Check the results without a key

```
uv run python -m engine.verify
```

This takes a few seconds and sends nothing to any AI. It replays every official game, works out
every forecast again, and learns again from the five rounds to confirm it gets the same settings.

## Run it from the start

Needs [uv](https://docs.astral.sh/uv/) and a free [Gemini API key](https://aistudio.google.com/apikey).

```
uv sync
echo "GEMINI_API_KEY=your-key" > .env
mkdir saved && mv runs finals saved/   # a new run makes new puzzles, so move the saved results away first

uv run python -m engine.cli collect    # download and freeze each day of news (about 5 minutes a day)
uv run python -m engine.cli learn      # five rounds on five days, no hand edits in between
uv run python -m engine.cli compare    # before against after, on four other days
uv run python -m engine.cli final      # three puzzles from three more days
```

Every model answer is saved, so if a run stops (a daily limit, a lost connection), the same
command carries on from where it was. Each forecast is saved before the first guess, and the code
stops if a later run would change it. That is why a new run needs the saved results moved away.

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

## Run the extra test

```
uv run python -m engine.benchmark gemini-3.1-flash-lite
uv run --with anthropic python -m engine.benchmark claude-haiku-5-5     # needs CLAUDE_API_KEY in .env
uv run python -m engine.benchmark --learning-only qwen-3.8-27b          # needs CEREBRAS_API_KEY in .env
```

## Tests

```
uv run pytest
uv run python check_puzzle.py finals/final-1.json
```

`check_puzzle.py` and `sample_puzzle.json` were supplied with the assignment and are unchanged.
