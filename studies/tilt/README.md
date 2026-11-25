# tilt

After a loss, is the next game worse? And does it depend on how long the player
waits before starting it: 30 seconds or 10 minutes?

"Tilt" is the poker word for playing worse after a bad beat, and every online
chess player has a story about it. It is also easy to measure badly. Players
who start another game right after a loss are not a random sample of players
or of moments, and a loss is often a symptom of a bad day rather than its
cause. The study is built around those two problems.

Results: [reports/report.md](reports/report.md).

## The sample: whole timelines, not single games

elo-drift sampled a few games from many players. This study does the reverse:
for each sampled chess.com player it reads **every live game they finished in
September and October 2026**, in order, whatever the cadence, the rules or
whether it was rated. A loss at bullet or at Chess960 is still the game just
lost when the next one starts.

Players are found the way elo-drift finds them: seeds from large club rosters,
then the opponent graph. They are stratified on the rating of the cadence
(blitz or rapid) they play most, in 200-point bands from 400 to 2199, with 36
players per band. A player enters the sample only with at least 20 scorable
games in the window, otherwise a comparison of their games with each other
says nothing.

Meeting players through games favours those who play a lot. For a question
about sessions, that is close to the population of interest, but it is a
selection: the results describe active players.

## What is measured

A **session** is a run of games with less than 30 minutes between the end of
one and the start of the next. Inside a session, each game has a **previous
game**, its result, the **wait** before the game (from the end of the previous
one to the start of this one, read from the PGN's `UTCDate`/`UTCTime` and the
archive's `end_time`), its **rank** in the session and the **losing streak**
behind it.

A game is **scorable** when it is rated standard chess at blitz or rapid, from
the initial position, with at least 20 plies. Four outcomes are measured on it:

- **accuracy**, recomputed by Stockfish 19 at depth 12 like every study of the
  repository (8 opening plies skipped), on the player's side only;
- **blunders per 100 moves**, from the same pass (a move that gives away at
  least 20 points of expected score);
- **result against expectation**: the score (1, ½, 0) minus the Elo expectation
  of the rating gap;
- **time per move**: the mean seconds the player spent per move after the
  opening, read from the `%clk` comments.

The engine is the expensive part, so it is run on at most 60 scorable games per
player: one contiguous run, placed at random in the player's window. A run
rather than a random subset keeps each game next to the one before it, so the
previous game's own accuracy is known too. The engine-free outcomes use every
scorable game, with each player weighted equally.

## How it is compared

Every model compares a player with themselves. A fixed effect per (player,
time control) absorbs everything stable about who plays and at which clock, and
errors are clustered by player. The reference is **a game after a win**, not
the first game of a session: both groups chose to play on, which is what keeps
the selection of who keeps playing from driving the comparison.

The controls each answer one alternative explanation:

- **rank in the session** (dummies up to 10+): late games may be worse for
  everyone, which is fatigue, not tilt;
- **the rating gap to the opponent**: after a loss the rating drops a little
  and the next opponent is a little weaker, an easier game that would hide a
  drop in quality;
- **the player's rating against their own mean over the window**: a slow trend,
  improving or sliding, that a fixed effect alone would miss;
- **the colour**.

One alternative explanation needs more than a control: **form**. A player
having a bad day plays badly, loses, and plays badly again, with no tilt at
all. The study therefore also compares losses and wins *played equally well*,
by adding the previous game's own accuracy to the model. What remains is the
effect of the result itself.

Then the loss effect is broken down by the wait before the next game, by the
length of the losing streak, by rating group and by cadence. For the wait, a
single split at 30 seconds also tests the question as it was asked: the effect
of a loss after a quick relaunch, after a longer wait, and the difference.
Two behavioural measures need no engine at all: whether the player plays on
after a loss, and how quickly.

The result outcome carries a known bias that the others do not. After a loss,
the rating has just fallen, partly by bad luck, so the Elo expectation of the
next game understates the player. Their score then tends to beat expectation
even with no change in play. Accuracy does not depend on the rating, which is
why it is the primary outcome.

## Running it

From the repository root, with `PYTHONPATH="src;studies/tilt/src"` on Windows,
or after `pip install -e .`.

```bash
python -m tilt.cli collect               # ~800 chess.com requests, a few minutes
python -m tilt.cli evaluate --workers 4  # Stockfish on ~19,000 games, about 2.5 h
python -m tilt.cli report                # tables and figures in reports/
```

Every command resumes where it stopped. The protocol (window, bands, session
break, gap bins, caps) is in [config.py](src/tilt/config.py).

## Files

```
src/tilt/
  config.py      the protocol
  timeline.py    one player's games in order, sessions, gaps, streaks, clock times
  crawl.py       sampling players and reading their window
  seeds.py       club rosters that start the walk
  dataset.py     the analysis frame, joined with the engine's scores
  statistics.py  within-player least squares, errors clustered by player
  analysis.py    the models
  report.py      tables and figures
reports/
  report.md      the results
  tables/        every estimate, as CSV, and sample.json
  figures/       the loss effect by wait, streak and rating, per outcome
```

Data lives under `data/tilt/` (not tracked): `raw/timelines.jsonl` (one line per
player, every live game of the window), `raw/scored_games.jsonl` (the games sent
to the engine, with their PGN) and `processed/evaluations.csv`.
