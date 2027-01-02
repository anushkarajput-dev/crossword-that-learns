# Crossword engine: the architecture, explained simply

How the engine is put together, in plain language.

## 1. The idea in one paragraph

A **creator** turns one day's news into a crossword. Three **personas** (a sports fan, an entertainment fan and a current affairs fan) try to solve it. The goal is that each persona solves 5 or 6 of the 8 words. After every puzzle the creator looks at how they played and adjusts itself, with no human help. It does this for 5 rounds, then makes 3 final puzzles.

## 2. The five parts

| Part | Job | Built with |
|---|---|---|
| **News collector** | Downloads one day's articles and freezes them | Code |
| **Creator** | Picks 8 words, builds the grid, writes the clues | AI for words and clues, code for the grid |
| **Player** | Plays the puzzle as each of the three personas | AI |
| **Referee** | Holds the answers, marks guesses, applies the give-up rule | Code |
| **Learner** | Reads the results and updates the creator | Code |

**Rule of thumb:** AI handles language. Code handles anything that must be exactly right.

## 3. The picture

```
   News for one day
          |
          v
   +-------------+        puzzle WITHOUT answers       +-----------+
   |   CREATOR   | ----------------------------------> |  PLAYER   |
   | words, grid,|                                     | 3 personas|
   |   clues     |        puzzle WITH answers          +-----------+
   +-------------+ ------------------+                       |
          ^                          v                       | guesses
          |                    +-----------+                 |
          |                    |  REFEREE  | <---------------+
          |                    +-----------+
          |                          |
          |                          | who solved what
          |                          v
          |                    +-----------+
          +------------------- |  LEARNER  |
            updated settings   +-----------+
```

## 4. One round, step by step

1. **Collect.** Freeze about 90 articles from one Indian calendar day: sports, entertainment, and politics, business and tech. The text comes from GDELT, which publishes articles as short overlapping pieces; code joins them back together.
2. **Find answers.** AI reads them and suggests about 70 answers, one topic at a time: a third from headlines and the rest from inside the stories. Code keeps only words that really are in the story, and only if the AI and the news site agree on the topic.
3. **Estimate difficulty.** For each word and each persona, the creator estimates the chance of a solve.
4. **Build the grid.** Code makes up to 480 valid 9×9 grids of 8 crossing words, from all the words and from easier and harder sets of them. Every grid has at least 2 words per topic and 3 well-known words, and uses no story twice. It keeps the one with the highest average chance of landing on 5 or 6 across the three personas (the weakest persona breaks a tie), and decides which clues should be direct, fair or tricky.
5. **Write clues.** AI writes each clue from its story, in the style asked for. Code rejects a clue that holds its own answer or another answer in the puzzle. A second AI model checks every clue against the story. A clue that fails is rewritten, twice at most; if it still fails, the word is dropped and the grid is chosen again.
6. **Lock a prediction.** The creator saves its forecast, such as "sports fan will solve 5.4 words", before anyone plays. If a later run would change it, the code stops.
7. **Play.** Each persona gets its reading, the clues and the letters on the board so far. It picks a clue and guesses, and the referee says right or wrong. A guess that can't fit the squares is handed back, as a pencil would show, at most twice. A third one that doesn't fit is played as it is and counts as a miss. That is a known fault, left alone so the player stays the same throughout; the README says how often it happened.
8. **Score.** The referee stops a persona that hits its limit of misses in a row. Nothing after that point is recorded.
9. **Learn.** The learner compares forecast with result and updates the creator for the next round.

## 5. How the creator learns

The creator's "brain" is a short list of numbers called **weights**. Each weight says how much one thing helps a persona solve a word:

| Thing it looks at | Example question |
|---|---|
| Reads the topic in full | Is this a sports word, and is this the sports fan? |
| In a headline | Did the answer appear in a headline anyone could see? |
| Well known | Could someone get it from general knowledge, without the news? |
| Clue directness | Does the clue echo the headline, or hint from a deeper detail? |
| Word length | Is it 4 letters or 9? |
| Crossings | How many letters do other words give away? |

**Example of one lesson:** the creator predicts the sports fan will solve 5 words, but they solve 3. The learner sees that the 3 missed words appeared only inside film and business articles, which the sports fan never read. It lowers the baseline, meaning words a persona hasn't read are harder than assumed. Headline words now look relatively safer, so the next puzzle uses more of them.

We choose which things it looks at. The creator learns how much each one matters.

The starting weights are our guesses, written before any game. After each round the learner refits them on every guess so far, always starting again from those first guesses so nothing is counted twice. Words a persona never reached before giving up are left out, because they say nothing about difficulty.

Each version is saved as a file (`policy_v0.json` to `policy_v5.json`), so anyone can see what changed.

## 6. Three walls that keep it honest

1. **The player never sees answers.** It receives a version of the puzzle with the answers removed.
2. **The creator never calls the player.** It can't test drafts until one works. It only sees results after a real round.
3. **The player never changes.** Its prompt and model are fixed and recorded in every log entry.

Automated tests check each wall.

## 7. How we test the improvement

One game is noisy, and every round has different news, so "round 5 beat round 1" proves little. Instead:

- Keep a copy of the creator that **never learns**.
- After the 5 rounds, give both creators the same 4 new days, and have the same player play each puzzle twice.
- Compare how often each puts personas on 5 or 6, and how accurate each one's forecasts are.

Then run the final creator on 3 more unseen days. Those are the puzzles submitted. Nothing is learned from them.

## 8. What comes out

| File | What it is |
|---|---|
| `finals/final-1.json`, `final-2.json`, `final-3.json` | The 3 puzzles, with how each persona played |
| `improvement-log.md` | One entry per round: forecast, scores and what changed |
| `runs/compare/report.md` | The creator before and after learning, on the same days |
| `runs/policies/policy_v0.json` to `policy_v5.json` | The creator's weights after each round |
| `data/manifests/` | Headlines, links and times of every article used |

## 9. Known limits

- **Sport is thin.** GDELT carries little of it, so the sports fan often has fewer stories than the other two. 25 December had the least, so that day was skipped.
- **The test is small.** Four days is enough to see a large improvement, not a small one.
- **The player is a language model.** It remembers every story it read and knows more than most people, so a puzzle that is right for it may be hard for a person.

## 10. Words used here

| Word | Meaning |
|---|---|
| **Persona** | One of the three pretend players, defined by what they read |
| **Snapshot** | The saved, frozen list of one day's articles |
| **Weight** | A number saying how much one factor affects solving |
| **Policy** | The creator's full settings: its weights |
| **On target** | A persona solved 5 or 6 words |
| **Called shot** | A forecast saved before the round is played |
