# Do players learn opening traps? Lichess and chess.com, 2018-2025

## In short

- **Victims learned the Stafford Gambit.** After Eric Rosen's video in August
  2020, the share of Lichess players who fall for it dropped from 27% to 16%
  at 1200-1599 and from 14% to 7% at 1600-1999. Above 2000 almost nobody fell
  for it, even before.
- **It stayed popular anyway.** The share of players who answer 3.Nxe5 with
  3...Nc6 went from about 5% in 2018 to over 50% in 2021 at 1200-1999, and was
  still around 40% in 2025.
- **Under 1200 the learning wears off.** On Lichess the fall rate went from 33%
  to 21% in 2022, then back up to 25% by 2025.
- **Rosen's Englund trap went the same way.** After its video, its fall rate
  was divided by two or more at 1200-1999.
- **Most traps that no video made famous barely moved.** Scholar's mate
  catches 11 to 14% of victims under 1200, year after year. The Kieninger and
  the Siberian caught more victims after the 2020 boom, not fewer.

## What a trap opening is

A trap opening steers the game towards a position where the natural move loses.
The player who sets it, the *setter*, often gives up something to get there: a
pawn in a gambit, or a weak-looking piece. The opponent, the *victim*, sees a
free capture or an obvious reply. If they take it, the setter wins material or
mates at once. If they find the right move, the setter is usually worse off.

The Stafford Gambit is the clearest example: 1.e4 e5 2.Nf3 Nf6 3.Nxe5 Nc6!?
Black gives a pawn. After 4.Nxc6 dxc6 5.d3 Bc5, the natural 6.Bg5, pinning the
knight, loses: 6...Nxe4! and the queen cannot be taken without mate.

## The question

In 2020 the online chess pool grew fast: the lockdowns, then *The Queen's
Gambit*. At the same time, streamers turned some traps into hits. Eric Rosen's
Stafford Gambit video came out on 1 August 2020.

A trap only works on players who don't know it. If a trap becomes famous, the
pool should learn it, and fewer victims should fall for it. This study measures
that, from 2018 to 2025, on both sites.

## How it is measured

For each trap, three things, by quarter and rating group:

- **The entry rate**: where the setter chooses the line, the share of games
  that take it. For the Stafford, the share of 3...Nc6 after 3.Nxe5.
- **The frequency**: games reaching the trap position per 10,000 games. It
  says how often a player meets the trap at all.
- **The fall rate**: among games reaching the trap, the share where the
  victim's reply leaves the setter two pawns up or more, as judged by
  Stockfish 19. It counts every losing reply, not only the textbook one.

All three are proportions, so the growth of the sites does not inflate them.

Lichess numbers come from its opening explorer, which counts every rated game
by position, so they are not a sample. Lichess files a game under the average
rating of both players. chess.com has no such tool: its fall rates come from
about 720,000 trap games found by following setters through their archives,
grouped by the victim's own rating. Its entry rates were read by hand from its
explorer. The [README](../README.md) gives the full method.

## The Stafford Gambit: a wave, then learning

![Stafford Gambit](figures/stafford.png)

**The trap became fashionable.** On Lichess, the share of players answering
3.Nxe5 with 3...Nc6 went from about 5% in 2018 to over 50% in mid-2021 at
1200-1999. It then fell back and settled around 40% in 2025: still eight
times more than before the video. chess.com shows the same shape, read by
hand: 5% in 2018, 34% in 2021, 19% in 2025.

| Lichess, entry rate | 2018 | 2021 | 2025 |
|---|---|---|---|
| <1200 | 6.0% | 36.7% | 19.9% |
| 1200-1599 | 6.1% | 51.8% | 39.2% |
| 1600-1999 | 4.8% | 51.5% | 41.3% |
| 2000+ | 2.6% | 35.2% | 27.1% |

Each cell holds between 50,000 and 3.5 million games, so no 95% interval
reaches more than 0.1 point either side of its rate.

The frequency follows. At 1200-1599, the trap position appeared in 0.8 games
out of 10,000 in 2018, and in 15 out of 10,000 at the peak in spring 2021.

**Victims learned.** As the trap spread, fewer players fell for it.

| Lichess, fall rate | 2018-19 | 95% interval | 2025 | 95% interval |
|---|---|---|---|---|
| <1200 | 33.0% | 31.6-34.4 | 24.7% | 24.2-25.1 |
| 1200-1599 | 27.0% | 26.5-27.6 | 16.1% | 15.9-16.2 |
| 1600-1999 | 14.2% | 13.8-14.7 | 7.1% | 7.0-7.2 |
| 2000+ | 2.8% | 2.3-3.4 | 1.7% | 1.6-1.8 |

The drop came in 2020-2021, at the same time as the trap's popularity, and the
fall rate has stayed down since. On chess.com, the 1200-1599 fall rate went
from 26% before the video to 15% from a year after it, a drop of 11 points
(95% interval 4 to 18). The before figure rests on only 171 games.

**Three things stand out:**

- **Learning depends on level.** At 1200-1999, the fall rate was roughly
  halved. Above 2000 there was nothing to learn: almost nobody fell for it,
  even in 2018.
- **Under 1200, learning wears off.** On Lichess the fall rate went down to
  21% in 2022 (95% interval 20.7-21.3), then back up to 24.7% by 2025
  (24.2-25.1). chess.com points the same way, from 20% to 28%, but its 2025
  figure rests on 85 games and its interval (20-39%) overlaps 2022's. New
  beginners keep arriving
  without having seen the video, while the trap has become less common at
  their level. That fits a pool that renews itself, though this study does not
  test it directly.
- **The trap is still played.** Even half as effective, it stayed popular.

## Scholar's mate: nothing to learn

![Scholar's mate](figures/scholars-mate.png)

Scholar's mate (1.e4 e5 2.Bc4 Nc6 3.Qh5, aiming at 4.Qxf7#) is the opposite
case. Everyone has known it for a long time. Through 2018-2025:

- **It is common**: 74 to 97 games out of 10,000 under 1200, 35 to 48 at
  1200-1599.
- **It is played as often**: 3.Qh5 is chosen in 14-20% of the games where it
  can be played under 1200, and 9-13% at 1200-1599.
- **It works just as rarely**: 11-14% of victims under 1200 fall, 7-9% at
  1200-1599. On chess.com, 7-12% under 1200.

With hundreds of thousands of games a year, the 95% intervals of these Lichess
rates reach at most 0.2 point either side, and those of the chess.com rates
under 1200 at most 0.5 point.

The 2020 boom brought millions of beginners, and the fall rate under 1200 rose
slightly in 2020-2021 (11% to 14%) before going back to 11%. A well-known trap
leaves nothing for the pool to learn.

## The other traps

Fall rate before the event and from 12 months after it, on Lichess. The event
is the trap's video where there is one, otherwise the start of the 2020 boom.
The months in between are left out. Entry rates cover all ratings.

| Trap | Event | Entry 2018 → 2021 → 2025 | Fall, 1200-1599 | Fall, 1600-1999 |
|---|---|---|---|---|
| Englund, Rosen's trap (2...Bc5) | video, 2020-11 | 6.9% → 22.8% → 14.4% | 58% → 35% | 57% → 25% |
| Englund, 6.Bc3 (1...e5) | 2020 boom | 3.5% → 6.8% → 7.2% | 37% → 22% | 36% → 21% |
| Fishing Pole (4...Ng4) | video, 2021-06 | 2.5% → 1.7% → 0.8% | 31% → 27% | 13% → 11% |
| Blackburne Shilling (3...Nd4) | 2020 boom | 4.7% → 4.7% → 3.6% | 62% → 60% | 54% → 53% |
| Lasker trap (2...e5) | 2020 boom | 4.2% → 4.2% → 3.9% | 54% → 51% | 47% → 44% |
| Caro-Kann smothered mate (5.Qe2) | 2020 boom | 10.0% → 10.2% → 10.2% | 34% → 36% | 15% → 14% |
| Kieninger trap (2...e5) | 2020 boom | 8.2% → 8.2% → 7.3% | 59% → 61% | 39% → 51% |
| Siberian trap (6...Qc7) | 2020 boom | 6.4% → 5.1% → 4.1% | 37% → 46% | 26% → 33% |
| Noah's Ark (5...b5) | 2020 boom | 66.3% → 67.1% → 68.2% | 87% → 86% | 71% → 74% |

The 95% interval of each change reaches at most 1.5 points either side, with
three exceptions at 1200-1599, where the games are fewer: the Caro-Kann (+1.9,
-0.5 to +4.4), the Kieninger (+1.9, 0.0 to +3.8) and the Siberian (+9.2, +2.7
to +15.6). Every interval is in `before_after.csv`.

- **Rosen's Englund trap** follows the Stafford: a wave after its video, and a
  fall rate divided by two or more at 1200-1999.
- **The classic Englund is the exception.** It has no video of its own, yet
  its fall rate dropped by 15 points on Lichess, from 37% to 22% at 1200-1599
  and from 36% to 21% at 1600-1999 (95% intervals within half a point). On
  chess.com it went from 47% to 22% at 1200-1599 (a drop of 25 points, 95%
  interval 19 to 30). Both Englund lines start with 1.d4 e5, which twice as
  many players chose after 2020 (3.5% to 6.8%), and the after period only
  starts in March 2021, after Rosen's video. Players who learned his line may
  have learned the gambit as a whole, but this study cannot separate that from
  the boom.
- **The other traps without a video** barely moved, and for the Kieninger
  and the Siberian, victims fell *more* often after 2020. The likely reason is
  the boom itself: at the same rating, the new players were less experienced.
  These traps are rare, so the boom brought new victims rather than knowledge.
- **The Noah's Ark entry, 5...b5, is a standard move** of that line, not a
  choice to set a trap. Its entry rate says nothing about the trap.

Only five traps had enough games on chess.com: Stafford, both Englund lines,
Blackburne Shilling and Scholar's mate.

## Limits

- **Lichess files a game under the average rating of both players**, not the
  victim's. Its 1200-1599 group holds some victims rated outside that range.
  chess.com groups use the victim's own rating, so the two sites' groups do
  not cover the same players.
- **The Lichess intervals only measure chance.** The explorer counts every
  game, so with millions of games they are a fraction of a point wide. They
  say nothing about the pool changing under the numbers, which is the larger
  doubt.
- **A falling fall rate is not proof of learning.** Later setters may choose
  their victims differently, and the boom changed who sits at a given rating.
  The video traps fell much more than most traps dated by the boom alone,
  which points to learning. The classic Englund fell too, though, and this
  is a comparison, not an experiment.
- **The chess.com sample follows setters.** Its victims are players who met a
  setter, with at most 10 games per setter in a cell. Before 2020 the video
  traps were rare there: fewer than 80 Stafford games a year.
- **chess.com stops at 1799.** Its 1600-1999 group only holds 1600-1799.
- **chess.com entry rates were read by hand** from its explorer, and have no
  interval.
- **A fall is a reply that leaves the setter two pawns up**, by Stockfish 19
  at depth 20. Another threshold would give other levels.

Each trap has its own figure in [figures/](figures/), and every number is in
[tables/](tables/).
