# Improvement log

Written by `engine/learner.py` and `engine/rounds.py`, not by hand.

Player: `gemini-3.5-flash-lite/low/299eac6c`. Target: each persona solves 5 or 6 of 8.

## Round 1: news from 2026-12-21

Policy v0 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 5.6 words, 69% on target | 8 | no | no |
| entertainment_fan | 5.6 words, 76% on target | 6 | yes | no |
| current_affairs_fan | 5.4 words, 68% on target | 7 | no | no |

**What the creator changed (v0 to v1)**, refit on 24 attempts from this round and 0 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -1.50 | -0.50 | +1.00 |
| in_headline | +2.00 | +2.33 | +0.33 |
| reads_topic | +2.00 | +2.41 | +0.41 |
| clue_directness | +0.50 | +0.41 | -0.09 |
| length | +0.00 | +0.10 | +0.10 |
| letters_revealed | +2.00 | +2.38 | +0.38 |
| well_known | +1.00 | +1.18 | +0.18 |

Biggest lesson: words a persona has not read about are easier than assumed.

## Round 2: news from 2026-12-22

Policy v1 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 5.5 words, 58% on target | 5 | yes | yes |
| entertainment_fan | 6.1 words, 60% on target | 6 | yes | no |
| current_affairs_fan | 6.0 words, 63% on target | 7 | no | no |

**What the creator changed (v1 to v2)**, refit on 24 attempts from this round and 24 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.50 | -0.47 | +0.03 |
| in_headline | +2.33 | +2.47 | +0.15 |
| reads_topic | +2.41 | +2.75 | +0.34 |
| clue_directness | +0.41 | +0.25 | -0.16 |
| length | +0.10 | +0.06 | -0.04 |
| letters_revealed | +2.38 | +1.76 | -0.62 |
| well_known | +1.18 | +1.32 | +0.14 |

Biggest lesson: crossing letters help less than assumed.

## Round 3: news from 2026-12-23

Policy v2 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 5.4 words, 60% on target | 6 | yes | no |
| entertainment_fan | 5.7 words, 63% on target | 7 | no | no |
| current_affairs_fan | 6.0 words, 58% on target | 8 | no | no |

**What the creator changed (v2 to v3)**, refit on 24 attempts from this round and 48 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.47 | -0.06 | +0.40 |
| in_headline | +2.47 | +2.40 | -0.07 |
| reads_topic | +2.75 | +2.78 | +0.03 |
| clue_directness | +0.25 | +0.07 | -0.18 |
| length | +0.06 | +0.02 | -0.05 |
| letters_revealed | +1.76 | +1.34 | -0.42 |
| well_known | +1.32 | +1.42 | +0.10 |

Biggest lesson: crossing letters help less than assumed.

## Round 4: news from 2026-12-24

Policy v3 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 6.0 words, 54% on target | 6 | yes | no |
| entertainment_fan | 5.9 words, 56% on target | 4 | no | yes |
| current_affairs_fan | 5.9 words, 56% on target | 5 | yes | no |

**What the creator changed (v3 to v4)**, refit on 24 attempts from this round and 72 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.06 | -0.40 | -0.34 |
| in_headline | +2.40 | +2.46 | +0.06 |
| reads_topic | +2.78 | +3.09 | +0.31 |
| clue_directness | +0.07 | +0.03 | -0.04 |
| length | +0.02 | +0.04 | +0.02 |
| letters_revealed | +1.34 | +1.44 | +0.10 |
| well_known | +1.42 | +1.66 | +0.25 |

Biggest lesson: words a persona has not read about are harder than assumed.

## Round 5: news from 2026-12-26

Policy v4 made this puzzle. Player `gemini-3.5-flash-lite/low/299eac6c` (unchanged).

| Persona | Forecast | Solved | On target (5 or 6) | Gave up |
|---|---|---|---|---|
| sports_fan | 5.7 words, 56% on target | 6 | yes | no |
| entertainment_fan | 5.7 words, 64% on target | 5 | yes | no |
| current_affairs_fan | 5.7 words, 58% on target | 5 | yes | no |

**What the creator changed (v4 to v5)**, refit on 24 attempts from this round and 96 earlier:

| Weight | Before | After | Change |
|---|---|---|---|
| baseline | -0.40 | -0.31 | +0.09 |
| in_headline | +2.46 | +2.44 | -0.02 |
| reads_topic | +3.09 | +3.31 | +0.22 |
| clue_directness | +0.03 | +0.28 | +0.24 |
| length | +0.04 | -0.12 | -0.16 |
| letters_revealed | +1.44 | +1.72 | +0.28 |
| well_known | +1.66 | +1.30 | -0.37 |

Biggest lesson: famous words are harder than assumed.

## All rounds

| Round | News | Policy | Puzzle it made | Solved (sports, entertainment, current affairs) | On target | Average forecast miss |
|---|---|---|---|---|---|---|
| 1 | 2026-12-21 | v0 | 5 headline words, 4 well known, 5 direct and 3 tricky clues | 8, 6, 7 | 1 of 3 | 1.5 words |
| 2 | 2026-12-22 | v1 | 3 headline words, 3 well known, 2 direct and 4 tricky clues | 5, 6, 7 | 2 of 3 | 0.5 words |
| 3 | 2026-12-23 | v2 | 0 headline words, 4 well known, 3 direct and 4 tricky clues | 6, 7, 8 | 1 of 3 | 1.3 words |
| 4 | 2026-12-24 | v3 | 0 headline words, 3 well known, 0 direct and 4 tricky clues | 6, 4, 5 | 2 of 3 | 0.9 words |
| 5 | 2026-12-26 | v4 | 0 headline words, 3 well known, 2 direct and 4 tricky clues | 6, 5, 5 | 3 of 3 | 0.6 words |

Each round uses different news, so one round being better than another proves little. The fair test is in `runs/compare/report.md`.
