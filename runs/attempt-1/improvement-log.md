# Improvement log

Written by `engine/learner.py` and `engine/rounds.py`, not by hand.

Player: `gemini-3.5-flash-lite/low/299eac6c`. Target: each persona solves 5 or 6 of 8.

## Round 1: news from 2026-12-21

Policy v0 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 6.0 words, 58% on target | 7 | no | no |
| entertainment_fan | 5.9 words, 70% on target | 8 | no | no |
| current_affairs_fan | 5.3 words, 76% on target | 5 | yes | no |

**What the creator changed (v0 to v1)**, refit on 24 attempts from this round and 0 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -1.50 | -0.73 | +0.77 |
| in_headline | +2.00 | +2.39 | +0.39 |
| reads_topic | +2.00 | +2.56 | +0.56 |
| clue_directness | +0.50 | +0.50 | +0.00 |
| length | +0.00 | -0.12 | -0.12 |
| letters_revealed | +2.00 | +2.24 | +0.24 |
| well_known | +1.00 | +0.73 | -0.27 |

Biggest lesson: words a persona has not read about are easier than assumed.

## Round 2: news from 2026-12-22

Policy v1 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 6.3 words, 55% on target | 6 | yes | no |
| entertainment_fan | 5.6 words, 63% on target | 7 | no | no |
| current_affairs_fan | 5.5 words, 62% on target | 7 | no | no |

**What the creator changed (v1 to v2)**, refit on 24 attempts from this round and 24 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.73 | -0.73 | +0.00 |
| in_headline | +2.39 | +2.39 | +0.01 |
| reads_topic | +2.56 | +2.73 | +0.18 |
| clue_directness | +0.50 | +0.36 | -0.14 |
| length | -0.12 | -0.10 | +0.02 |
| letters_revealed | +2.24 | +2.34 | +0.10 |
| well_known | +0.73 | +1.42 | +0.68 |

Biggest lesson: famous words are easier than assumed.

## Round 3: news from 2026-12-23

Policy v2 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 6.2 words, 50% on target | 7 | no | no |
| entertainment_fan | 6.2 words, 58% on target | 7 | no | no |
| current_affairs_fan | 6.5 words, 44% on target | 6 | yes | no |

**What the creator changed (v2 to v3)**, refit on 24 attempts from this round and 48 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.73 | -0.64 | +0.09 |
| in_headline | +2.39 | +2.43 | +0.04 |
| reads_topic | +2.73 | +2.90 | +0.17 |
| clue_directness | +0.36 | +0.46 | +0.09 |
| length | -0.10 | -0.11 | -0.00 |
| letters_revealed | +2.34 | +1.96 | -0.38 |
| well_known | +1.42 | +1.73 | +0.32 |

Biggest lesson: crossing letters help less than assumed.

## Round 4: news from 2026-12-24

Policy v3 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 6.1 words, 59% on target | 7 | no | no |
| entertainment_fan | 5.9 words, 58% on target | 6 | yes | no |
| current_affairs_fan | 6.4 words, 44% on target | 8 | no | no |

**What the creator changed (v3 to v4)**, refit on 24 attempts from this round and 72 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.64 | -0.52 | +0.11 |
| in_headline | +2.43 | +2.67 | +0.24 |
| reads_topic | +2.90 | +3.00 | +0.09 |
| clue_directness | +0.46 | +0.40 | -0.06 |
| length | -0.11 | -0.09 | +0.01 |
| letters_revealed | +1.96 | +2.03 | +0.06 |
| well_known | +1.73 | +1.88 | +0.15 |

Biggest lesson: a word in a headline helps more than assumed.

## Round 5: news from 2026-12-26

Policy v4 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 6.4 words, 47% on target | 4 | no | no |
| entertainment_fan | 6.3 words, 53% on target | 7 | no | no |
| current_affairs_fan | 6.6 words, 39% on target | 8 | no | no |

**What the creator changed (v4 to v5)**, refit on 24 attempts from this round and 96 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.52 | -0.43 | +0.10 |
| in_headline | +2.67 | +2.13 | -0.54 |
| reads_topic | +3.00 | +2.65 | -0.34 |
| clue_directness | +0.40 | +0.45 | +0.05 |
| length | -0.09 | -0.08 | +0.02 |
| letters_revealed | +2.03 | +2.23 | +0.21 |
| well_known | +1.88 | +1.71 | -0.18 |

Biggest lesson: a word in a headline helps less than assumed.

## All rounds

| Round | News | Policy | Puzzle it made | Solved (sports, entertainment, current affairs) | On target | Average forecast miss |
|---|---|---|---|---|---|---|
| 1 | 2026-12-21 | v0 | 5 headline words, 6 well known, 5 direct and 3 tricky clues | 7, 8, 5 | 1 of 3 | 1.1 words |
| 2 | 2026-12-22 | v1 | 3 headline words, 6 well known, 1 direct and 3 tricky clues | 6, 7, 7 | 1 of 3 | 1.1 words |
| 3 | 2026-12-23 | v2 | 3 headline words, 5 well known, 0 direct and 3 tricky clues | 7, 7, 6 | 1 of 3 | 0.7 words |
| 4 | 2026-12-24 | v3 | 3 headline words, 3 well known, 0 direct and 3 tricky clues | 7, 6, 8 | 1 of 3 | 0.8 words |
| 5 | 2026-12-26 | v4 | 1 headline words, 6 well known, 0 direct and 3 tricky clues | 4, 7, 8 | 0 of 3 | 1.5 words |

Each round uses different news, so one round being better than another proves little. The fair test is in `runs/compare/report.md`.
