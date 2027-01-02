# Does the learning work for other players?

Written by `engine/benchmark.py`, not by hand.

Different AI models played the very same puzzles, with the same prompt, news and rules. For each one, the learner started from the same first guesses and learned from that player alone. Before each of rounds 2 to 5 it had to predict every guess first.

| Player | Average solved in rounds 1 to 5 | Prediction error, untrained | Prediction error, after learning | Change |
|---|---|---|---|---|
| gemini-3.5-flash-lite (official) | 6.1 of 8 | 0.623 | 0.431 | -31% |
| claude-haiku-5-5 | 5.3 of 8 | 0.559 | 0.435 | -22% |
| gemini-3.1-flash-lite | 5.9 of 8 | 0.619 | 0.469 | -24% |

Prediction error is log loss per guess; lower is better. It shows whether the lessons are true for that player, not whether its puzzles would hit the target.

## What was learned about each player

| Weight | First guess | gemini-3.5-flash-lite | claude-haiku-5-5 | gemini-3.1-flash-lite |
|---|---|---|---|---|
| baseline | -1.50 | -0.31 | -1.25 | -0.48 |
| in_headline | +2.00 | +2.44 | +1.80 | +2.60 |
| reads_topic | +2.00 | +3.31 | +3.70 | +3.38 |
| clue_directness | +0.50 | +0.28 | -0.15 | +0.11 |
| length | +0.00 | -0.12 | -0.35 | -0.18 |
| letters_revealed | +2.00 | +1.72 | +1.45 | +1.83 |
| well_known | +1.00 | +1.30 | +2.08 | +1.04 |

## Puzzles tuned for the official player, played by others

Games on target (5 or 6 of 8), first play only, on days not used for learning.

| Player | Days | Creator before learning | Creator after learning |
|---|---|---|---|
| gemini-3.5-flash-lite | 1 | 2 of 3 | 2 of 3 |
| claude-haiku-5-5 | 1 | 2 of 3 | 3 of 3 |
