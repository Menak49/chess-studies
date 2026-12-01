# tilt

After a loss, is the next game worse? Does it depend on how long the player
waits before starting it, 30 seconds or 10 minutes? And on the cadence?

"Tilt" is the poker word for playing worse after a bad beat, and every online
chess player has a story about it. It is also easy to measure badly. Players
who start another game right after a loss are not a random sample of players
or of moments, a loss is often a symptom of a bad day rather than its cause,
and a loss lowers the rating the next game is judged against. The study is
built around those problems.

Results: [reports/report.md](reports/report.md).

## The sample: whole timelines, not single games

elo-drift sampled a few games from many players. This study does the reverse:
for each sampled chess.com player it reads **every live game they finished from
November 2024 to October 2026**, in order, whatever the cadence, the rules or
whether it was rated. A loss at Chess960 is still the game just lost when the
next one starts.

Players are found the way elo-drift finds them: seeds from large club rosters,
then the opponent graph. They are sampled on **September and October 2026**
only: stratified on the cadence they play most there (bullet, blitz or rapid)
and on their rating there, in 200-point bands from 400 to 2199, with 36
players per (cadence, band) stratum: 972 players. A player enters the sample
only with at least 20 rated games in those two months, otherwise a comparison
of their games with each other says nothing.

The twenty-two months before (November 2024 to August 2026) were read
afterwards for the same players, by the `history` command, to narrow the
intervals, above all the per-player ones. They were read in batches (May
to August 2026, then November 2025 to April 2026, then November 2024 to October
2025), one file per batch. They add games, not players: who is in the sample
and in which stratum is decided on September and October 2026 alone. A player
active in that autumn may have played little or nothing before, or had no
account yet.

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

A game is **counted** when it is rated standard chess from the initial
position, at bullet, blitz or rapid. Two outcomes are measured on it, with no
engine:

- **the result against expectation**: the score (1, ½, 0) minus the Elo
  expectation of both ratings before the game. This is the main outcome;
- **time per move**: the mean seconds the player spent per move after the
  opening, read from the `%clk` comments.

chess.com archives give each side's rating **after** the game. A rating that
already contains the result cannot set the expectation of that game, so the
rating before a game is the player's rating after their previous game in the
same pool (same cadence and rules), and the opponent's is their rating after
the game minus the opposite of the player's own change. A player's first game
of each pool in the window has no rating before it and is left out of the
models.

An engine check comes from the first version of the study, which sampled blitz
and rapid players only. It re-analysed a run of up to 60 consecutive games per
player with Stockfish 19 at depth 12 (8 opening plies skipped): **accuracy**
and **blunders per 100 moves** (a move that gives away at least 20 points of
expected score). Those players are read again first by `collect`, so their
scores still join the new sample.

## How it is compared

Every model compares a player with themselves. A fixed effect per (player,
time control) absorbs everything stable about who plays and at which clock, and
errors are clustered by player. The reference is **a game after a win**, not
the first game of a session: both groups chose to play on, which is what keeps
the selection of who keeps playing from driving the comparison. The models
that use every game weigh each player equally.

The controls each answer one alternative explanation:

- **rank in the session** (dummies up to 10+): late games may be worse for
  everyone, which is fatigue, not tilt;
- **the rating gap to the opponent**, before the game: after a loss the rating
  drops a little and the next opponent is a little weaker;
- **the player's rating against their own mean in that pool over six months**
  (May to October 2026, November 2025 to April 2026, and so on back): a slow
  trend, improving or sliding, that a fixed effect alone would miss;
- **the colour**.

Three alternative explanations need more than a control:

- **The rating.** After a loss, the rating has just fallen, partly by bad
  luck, so the expectation of the next game may understate the player. The
  study compares the effect of the last game's result inside a session with
  its effect on the first game after a break (30 minutes to 2 hours, 2 to 12
  hours, 12 hours or more), restricted to a last game in the same rating pool.
  Tilt should fade with time; a rating artefact would not.
- **The rematch.** After a loss, players often rematch the winner, who may be
  stronger than their rating says. The loss effect is also measured against a
  new opponent only.
- **Form.** A player having a bad day plays badly, loses, and plays badly
  again. On the engine sample, the study compares losses and wins *played
  equally well*, by adding the previous game's own accuracy to the model.

Then the loss effect is broken down by the wait before the next game, by the
length of the losing streak, by cadence and by rating group. For the wait, a
single split at 30 seconds also tests the question as it was asked: the effect
of a loss after a quick relaunch, after a longer wait, and the difference.
Two behavioural measures complete it: whether the player plays on after a
loss, and how quickly.

## Profiles: does every player tilt?

The same comparison is also fitted on each player alone, for the result and
for the time per move, with errors clustered by session. One player's estimate
is mostly noise, so players are not labelled from it. Instead:

- a **random-effects model** (DerSimonian-Laird) splits the spread of the
  estimates into noise and a true spread between players, and gives the share
  of players whose true effect is below zero if that spread is normal;
- the **split in halves** measures each player twice, on alternate months
  (November, January, March... against December, February, April...), so that
  both halves span the whole window. They are different games, so a correlation between
  them can only come from a stable trait. Players are also split in thirds by
  their effect in one half (inside their cadence) and measured in the other,
  and the speed-up of one half is set against the result of the other;
- a **meta-regression** of the estimates on cadence, rating, number of games
  and session length asks what goes with a stronger effect;
- each estimate is **shrunk** towards the mean in proportion to its noise,
  which gives each player a probability that their effect is below zero.

Per-player estimates name players, so they stay under `data/` and only the
summaries are in `reports/`.

## Running it

From the repository root, with `PYTHONPATH="src;studies/tilt/src"` on Windows,
or after `pip install -e .`.

```bash
python -m tilt.cli collect               # ~2,000 chess.com requests, September-October
python -m tilt.cli history               # ~21,000 requests, November 2024-August 2026, ~3 h 30
python -m tilt.cli report                # tables and figures in reports/, ~15 min
python -m tilt.cli figures               # figures only, redrawn from reports/tables/
python -m tilt.cli personal <username>   # one player outside the sample
```

`collect` and `history` resume where they stopped. The protocol (sampling
months, window, strata, session break, gap and break bins) is in
[config.py](src/tilt/config.py). `report` reads the sample one player at a time
and turns their games into a frame 50 players at a time.

`personal` reads one named player's whole window (November 2024 to October
2026) and runs the same models on their games alone, with errors clustered by
session. That player is not added to the sample, and the result is written
under `data/tilt/processed/personal/`. Once
`report` has run, the player's own effects are also placed in the sample's
spread of players (`<username>_profile.csv`): shrunk towards the sample's
mean, with the probability that they are below zero and the share of sampled
players who tilt less.

`evaluate --workers 4` re-runs Stockfish on the first version's runs
(`data/tilt/raw/scored_games.jsonl`, about 19,000 games, 2.5 hours). Its scores
are in `data/tilt/processed/evaluations.csv` already.

## Files

```
src/tilt/
  config.py      the protocol
  timeline.py    one player's games in order, sessions, gaps, streaks, ratings before each game
  crawl.py       sampling players, reading their history, streaming the sample
  seeds.py       club rosters that start the walk
  dataset.py     the analysis frame, joined with the engine's scores
  statistics.py  within-player least squares, errors clustered by player
  analysis.py    the models
  profiles.py    the loss effect player by player: spread, split in halves, traits
  report.py      tables and figures
  personal.py    one named player, outside the sample
reports/
  report.md      the results
  tables/        every estimate, as CSV, and sample.json; profiles_*.csv for players' profiles
  figures/       result.png (in Elo points) and time_per_move.png: the loss effect by
                 wait, streak, break, cadence and rating; profiles.png by the player's
                 third in the other half. Accuracy has tables only.
```

Data lives under `data/tilt/` (not tracked):

- `raw/timelines.jsonl`: one line per sampled player, every live game of
  September and October 2026;
- `raw/history_from_<month>.jsonl`: the same players' earlier months, one file
  per batch;
- `raw/personal_from_2024-11.jsonl`: players read by `personal`;
- `v1/`: the first sample;
- `raw/scored_games.jsonl` and `processed/evaluations.csv`: the engine check;
- `processed/player_profiles.csv`: each sampled player's own estimates.
