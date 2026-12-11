# cheaters

How often does an ordinary player meet someone who is later banned for
cheating, how many rating points does it cost them, and how many come back?
chess.com and Lichess both promise to refund the points lost to a banned
player, under different rules. This study measures what actually happens, on
both sites, with the same protocol.

Results: [reports/report.md](reports/report.md).

## The rules each site announces

- **chess.com** closes the account (`status: closed:fair_play_violations` in
  the public API) and refunds the points its opponents lost in the previous
  three months, up to 100 games. The refund is visible in the rating after the
  victim's next game.
- **Lichess** marks the account (`tosViolation: true`). One minute after the
  mark, it refunds the rated games the cheater *created in the last 5 days*, at
  most 40, to the opponents whose rating was not provisional in that game. Each
  refund is capped at 150 points, and reduced by half of what the victim has
  regained since (`modules/mod/src/main/RatingRefund.scala` in the lila source).
  Games older than 5 days are never refunded.

## The sample

The same design on both sites: **324 players, 12 in each (cadence, band)
stratum**, three cadences (bullet, blitz, rapid) and nine 200-point bands. A
player's stratum is the cadence they play most in **July 2026** and their
median rating there; they need at least 20 rated games that month.

- chess.com bands run from 400 to 2199. The players are drawn at random from
  the 972 players of the tilt study, whose every game from May to October 2026
  is already stored, with November 2026 read for them here.
- Lichess bands run from 800 to 2599: Lichess ratings sit roughly 400 points
  above chess.com ones at the bottom of the scale (elo-drift conversion
  tables). The players are found from the Lichess accounts met by elo-drift,
  then through the opponent graph, as the tilt study does on chess.com.

The report groups the bands three by three: low, middle, high level. The
groups are only roughly comparable across sites. Its comparison of cadences
counts each game in the cadence it was played at, whatever the player's
stratum: a player keeps one rating per cadence.

There is no public list of banned accounts on either site, and refunds are
seen only from the victim's side. So the study starts from victims: every
opponent our players met in July 2026 has their status read in December
2026, four months later, which leaves time for most bans to happen.

## What is measured

- **Exposure**: the share of July games played against an account banned
  since (chess.com `closed:fair_play_violations`, Lichess `tosViolation`).
  Accounts closed for another reason, or by their owner, are counted apart.
- **Cost**: the result against the Elo expectation in those games, and the
  rating points they took.
- **Refunds**: a refund is a jump in rating that no game explains.
  - On Lichess the export gives each player's rating before the game and its
    change, so the gap between the rating after one game and the rating before
    the next one in the same pool is exact. A game started within 5 minutes of
    the previous one sometimes shows the rating from before that previous game
    (a stale snapshot, corrected at the next game); those gaps are ignored. A
    jump is attributed to the banned opponents the player lost points to, while
    not provisional, in the 5 days before it, split in proportion to the points
    lost. Negative jumps, which cannot be refunds, are attributed the same way
    and subtracted: they measure the noise.
  - chess.com archives only give the rating after each game. In a pool, an
    established player's change is 16 × (score − expectation) to within half a
    point in 98% of games (checked on the tilt data); the scale is
    re-estimated from the 31 nearest games to follow changes in RD. Whatever the
    game does not explain is the jump. The refund for a banned opponent is
    read in the first game the player plays in that pool after the opponent's
    last login (the API's `last_online`, the last moment the account was open),
    capped at the points lost to them. The same reading one game earlier is
    subtracted: it measures the refunds from other cheaters and the noise.
    Refunds sit exactly there: the jump is matched about 20% of the time in that
    game, 2 to 4% in the games before or after it.
  - On both sites, a pool where more than 2% of games show a negative jump is
    left out of the refund measurement: some of its games are probably missing.
- **Lasting effect on the rating**: a rating Δ points below a player's
  strength wins back about K × Δ × ln 10 / 1600 per game against honest
  opponents, where K is the change for a result a full point above expectation
  (measured in the games). The losses to cheaters therefore keep the rating
  below its level by 1600 × L / (K × ln 10) points, where L is the points lost
  to them per game played, after refunds.

## Limits

- Only cheaters who were caught are seen, so exposure is a lower bound.
- A banned account did not necessarily cheat in every game, or in the game
  against our player.
- `tosViolation` on Lichess also covers boosting and sandbagging; chess.com's
  `fair_play_violations` is specific to cheating.
- A ban that comes after December 2026 is missed, which shrinks exposure,
  mostly for late July games.

## Running it

From the repository root, with `PYTHONPATH="src;studies/tilt/src;studies/cheaters/src"`
on Windows (`:` elsewhere):

```
python -m cheaters.cli chesscom-games     # tilt data + 324 chess.com requests (November), ~5 min
python -m cheaters.cli chesscom-statuses  # one request per July opponent (107,817), ~2 h 30
python -m cheaters.cli lichess-sample     # one export per visited account (~370), ~1 h 10
python -m cheaters.cli lichess-games      # August games of the 324 players, ~1 h
python -m cheaters.cli lichess-statuses   # 300 accounts per request, ~1 h 40 (Lichess pauses it every ~14,000)
python -m cheaters.cli report             # tables and figures in reports/, ~1 min
```

Never run two Lichess commands at once. Every collecting command resumes where
it stopped.
