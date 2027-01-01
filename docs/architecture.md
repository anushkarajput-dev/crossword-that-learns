# Crossword engine: the architecture, explained simply

How the engine is put together, in plain language.

## 1. The idea in one paragraph

A **creator** turns one day's news into a crossword. Three **personas** (a sports fan, an entertainment fan and a current affairs fan) try to solve it. The goal is that each persona solves 5 or 6 of the 8 words. After every puzzle the creator looks at how they played and adjusts itself, with no help from you. It does this for 5 rounds, then makes 3 final puzzles.

## 2. The five parts

| Part | Job | Built with |
|---|---|---|
| **News collector** | Downloads one day's articles and freezes them | Code |
| **Creator** | Picks 8 words, builds the grid, writes the clues | AI for words and clues, code for the grid |
| **Player** | Plays the puzzle as each of the three personas | AI |
| **Referee** | Holds the answers, marks guesses, applies the give-up rule | Code |
| **Learner** | Reads the results and updates the creator | Mostly code, AI for clue-writing rules |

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

1. **Collect.** Download about 110 articles from one day: sports, entertainment, and politics, business and tech.
2. **Find answers.** AI reads them and lists about 40 possible answers, each with the sentence it came from. Code checks that the sentence really is in the article.
3. **Estimate difficulty.** For each word and each persona, the creator estimates the chance of a solve. For example, WICKET from a cricket headline: sports fan 90%, the others 70%.
4. **Build the grid.** Code makes thousands of valid 9×9 grids of 8 crossing words. It keeps the one most likely to put all three personas on 5 or 6.
5. **Write clues.** AI writes three clues per word, always using facts from the article. A second AI pass picks the best one.
6. **Check the rules.** Code confirms the grid size, word count, connections and dates. dubdub's own checker runs after the games, because it needs the three plays.
7. **Lock a prediction.** The creator saves its forecast, such as "sports fan will solve 5.4 words".
8. **Play.** Each persona gets its reading, the clues and the empty grid. It picks a word, guesses, and the referee says right or wrong.
9. **Score.** The referee counts solved words and stops a persona that hits its miss limit. Nothing after that point is recorded.
10. **Learn.** The learner compares forecast with result and updates the creator for the next round.

## 5. How the creator learns

The creator's "brain" is a short list of numbers called **weights**. Each weight says how much one thing helps a persona solve a word:

| Thing it looks at | Example question |
|---|---|
| Reads the topic in full | Is this a sports word, and is this the sports fan? |
| In a headline | Did the answer appear in a headline anyone could see? |
| Clue directness | Does the clue echo the headline, or hint from a deeper detail? |
| Word length | Is it 4 letters or 9? |
| Crossings | How many letters do other words give away? |

**Example of one lesson:** the creator predicts the sports fan will solve 5 words, but they solve 3. The learner sees that the 3 missed words appeared only inside film and business articles, which the sports fan never read. It lowers the baseline, meaning words a persona hasn't read are harder than assumed. Headline words now look relatively safer, so the next puzzle uses more of them.

You choose which things it looks at. The creator learns how much each one matters. That honest split belongs in your one-pager.

It also keeps up to 6 written **clue rules**, such as "name the event, not only the person". AI writes these from clues that went wrong.

Each version is saved as a file (`policy_v0.json` to `policy_v5.json`), so anyone can see what changed.

## 6. Three walls that keep it honest

1. **The player never sees answers.** It receives a version of the puzzle with the answers removed.
2. **The creator never calls the player.** It can't test drafts until one works. It only sees results after a real round.
3. **The player never changes.** Its prompt and model are fixed and recorded in every log entry.

Automated tests check each wall.

## 7. How you prove it improved

One game is noisy, and every round has different news, so "round 5 beat round 1" proves little. Instead:

- Keep a copy of the creator that **never learns**.
- After the 5 rounds, give both creators the same 8 new days.
- Compare how often each puts personas on 5 or 6, and how accurate each one's forecasts are.

Then run the final creator on 3 more unseen days. Those are the puzzles you send.

## 8. What comes out

| File | What it is |
|---|---|
| `final-1.json`, `final-2.json`, `final-3.json` | The 3 puzzles, with how each persona played |
| `IMPROVEMENT_LOG.md` | One entry per round: scores and what changed |
| `ONE_PAGER.md` | Your choices and results |
| `policy_v0.json` to `policy_v5.json` | The creator's settings after each round |

## 9. The website

Optional, given the 3 January deadline. A static site on Vercel's free plan. It only displays finished puzzle files, so nothing can break when a reviewer opens it.

- **First version:** one page where a visitor plays a final puzzle and sees the personas' scores.
- **Later, if time allows:** a side-by-side duel against one persona.

## 10. Words used here

| Word | Meaning |
|---|---|
| **Persona** | One of the three pretend players, defined by what they read |
| **Snapshot** | The saved, frozen list of one day's articles |
| **Weight** | A number saying how much one factor affects solving |
| **Policy** | The creator's full settings: weights plus clue rules |
| **On target** | A persona solved 5 or 6 words |
| **Called shot** | A forecast saved before the round is played |
