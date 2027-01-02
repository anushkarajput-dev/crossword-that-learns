# Attempt 1: it learned, but could not act on it

The first full run of five rounds, kept as it was. 4 of 15 games were on target, with no
upward trend. `improvement-log.md` here was written by the code during that run.

**What went wrong**

1. The creator correctly learned that the players were stronger than it assumed. But it chose
   from grids built at random, which were mostly easy words, so the lesson barely changed the
   puzzles. On two of these days, leaving out the easiest words raised its own forecast of
   hitting the target from 49% to 58%, and from 51% to 63%, with the same learned weights and
   the same number of grids tried.
2. Many answers were general words (SERIES, EVENT, CORPORATE), which are dull to solve.
3. Many sports stories were sorted as current affairs, so the wrong persona read them in full.

**What changed before attempt 2**

1. Grids are now built from easy, mixed and hard sets of words, and the learned forecast
   chooses between them.
2. Answers must be names or vivid, particular things, and each puzzle has at least 3
   well-known words.
3. Sports stories are recognised properly, and every day of news was rebuilt.

Attempt 2 starts from the same first guesses, and no weights were carried over. It uses the same
five learning days, so these fixes were made after seeing those days. Two practice puzzles, from
22 and 24 December, were also made before attempt 1 while fixing problems.

No puzzle was made from the before-and-after days or the final days before these fixes. Headlines
from 29 December, 31 December and 1 January were read, only to fix how sports stories are sorted.
