# Tilt: is the game after a loss worse? chess.com, November 2024-October 2026

## In short

- After a loss, the next game goes about **9 rating points** worse than after
  a win, for the same player at the same point of a session. After three
  losses in a row, about 16.
- It is the same at bullet, blitz and rapid, and at every level.
- Waiting 30 seconds or 10 minutes before the next game changes nothing. A
  break of a few hours removes most of it.
- After a loss, players stop more often; those who go on start sooner and
  play faster. The ones who speed up are not the ones who lose more.
- Players differ, and the difference is stable: the most affected third lose
  about 20 points after a loss, the least affected third nothing. 353 players
  out of 944 tilt with a probability above 90%; 6 are unaffected with that
  confidence; most cannot be read on their own.

The [README](../README.md) gives the design. In short, each player is compared
with themselves, and a game after a loss is compared with a game after a win
at the same rank in the session, so that the choice to keep playing, fatigue
and the player's level do not drive the comparison.

## The data

972 chess.com players, 324 per cadence (bullet, blitz, rapid), 36 in each
200-point band from 400 to 2199, with every live game they finished from
November 2024 to October 2026: 5,175,022 games.

The outcome is the **result**: the score (1, ½, 0) minus the Elo expectation of
both ratings before the game. It covers every rated standard game: 5,122,453
games, 2,366,667 at bullet, 1,730,320 at blitz and 1,025,466 at rapid. A
difference of 0.01 in score is about 7 rating points.

80% of the games follow another one by less than 30 minutes, and the median
wait between two games of a session is 9 seconds (7 at bullet, 10 at blitz,
18 at rapid).

## The game after a loss

| After a loss, against after a win | Score minus expectation | 95% interval | Rating points |
|---|---|---|---|
| Every game in a session | -0.013 | -0.016 to -0.011 | about 9 |
| Against a new opponent only | -0.013 | -0.015 to -0.010 | about 9 |
| After 1 loss in a row | -0.010 | -0.012 to -0.007 | about 7 |
| After 2 losses in a row | -0.017 | -0.021 to -0.013 | about 12 |
| After 3 or more | -0.023 | -0.029 to -0.017 | about 16 |

4,071,505 games played right after another one. Every estimate is far from
zero (p < 0.001).

These points come **on top of the rating the loss cost**: the expectation
already uses the rating as it stands after the loss. They are not the
**rematch** (rematches go a little worse, -0.018, but against a new opponent
the effect is the same), and not a **rating artefact**: if the lowered rating
understated the player, the next game would beat its expectation, not fall
short of it.

| By cadence | Bullet | Blitz | Rapid |
|---|---|---|---|
| Score minus expectation | -0.013 | -0.010 | -0.017 |

| By rating | 400-999 | 1000-1599 | 1600-2199 |
|---|---|---|---|
| Score minus expectation | -0.017 | -0.012 | -0.011 |

The intervals overlap: tilt is not stronger at bullet than at rapid.

![After a loss compared with after a win, in Elo points](figures/result.png)

## Waiting does not help; a break mostly does

Inside a session, the effect is the same whether the next game starts within
30 seconds (-0.015) or later (-0.012); the difference is +0.002 (-0.003 to
+0.007). By finer bins, from under 10 seconds to 10-30 minutes, none stands
out.

| The last game was a loss, against a win | Score minus expectation | 95% interval |
|---|---|---|
| Inside a session | -0.013 | -0.016 to -0.011 |
| After a 30 min to 2 h break | -0.006 | -0.014 to +0.001 |
| After a 2 to 12 h break | +0.002 | -0.005 to +0.009 |
| After a break of 12 h or more | -0.008 | -0.017 to +0.001 |

Half of the effect may remain after a short break, and none after two to
twelve hours. After twelve hours or more, the estimate is not significant but
not clearly zero, and its difference with the effect inside a session is not
significant either (-0.005, -0.015 to +0.005). Whatever remains the next day
cannot be the rating artefact, which would push the other way; it may be a bad
stretch that lasts longer than a day.

## Players stop more often, and speed up

| After a loss, against after a win | Estimate | 95% interval |
|---|---|---|
| Plays another game in the session | -5.2 points | -6.3 to -4.1 |
| Wait before the next game | 18% shorter | 14% to 22% |
| Time spent per move | 2.8% less | 2.6% to 3.1% |

The speed-up is 3.6% at blitz, 4.5% at rapid and 0.6% at bullet, where there
is little time to save. It grows with the streak (4.1% after three losses) and
is about 1% or less after a break.

![Time per move after a loss compared with after a win](figures/time_per_move.png)

## Some players tilt, others do not

Fitted on each player alone, the comparison gives one estimate per player: 944
players have at least 30 games after a loss and 30 after a win, 2,287 games for
the median player. A random-effects model splits the spread of these estimates
into noise and a true spread between players:

| Player's own loss effect on the result | Score minus expectation | Rating points |
|---|---|---|
| Average player | -0.013 | about 9 |
| True spread between players (one standard deviation) | 0.014 | about 10 |
| The most affected third | -0.028 | about 20 |
| The least affected third | +0.003 | none |

About four players in five lose something after a loss.

**It is a trait.** Each player is measured twice, on alternate months, so that
both halves span the whole window on different games. The effect in one half
predicts the other (correlation 0.13, 0.06 to 0.19), and the players of each
third, formed on one half, keep their rank in the other:

| Third, by the player's tilt in the other half | Most | Middle | Least |
|---|---|---|---|
| After a loss, against after a win | -0.021 | -0.012 | -0.009 |
| Rating points | about 14 | about 8 | about 6 |

The gap between the first and last third is -0.012 (-0.016 to -0.007).

**Who tilts can be said for some players only.** In the median player's
estimate, 31% of the variance is the player and 69% is noise. After shrinking
each estimate towards the mean in proportion to its noise, 353 players tilt
with a probability above 90%, and 6 are unaffected with that confidence.
Reading the median player on their own, with 80% of the estimate being the
player, would take about 20,000 games.

**Little predicts it.** Of cadence, rating, number of games and session
length, only cadence and rating go with it, and weakly: rapid players tilt a
little more than blitz players (0.006, p = 0.009), stronger players a little
less (0.003 per 500 points, p = 0.005). Five terms were tested; these are
hints.

**Speeding up is a clearer trait, but a different one.** 69% of the median
player's estimate of the speed-up is the player; 595 players speed up after a
loss with a probability above 90%, 21 slow down. The most affected third speed
up by about 5%, the least affected not at all, and the two halves correlate
at 0.35. But a player's speed-up in one half does not predict their tilt on
the result in the other (correlation +0.02, -0.04 to +0.09): rushing the next
game is a habit, not how the loss costs points.

![Players by their tilt in the other half](figures/profiles.png)

## The engine check

A first version of the study re-analysed up to 60 games per player of 322
blitz and rapid players with Stockfish 19 at depth 12: 11,609 games played
right after another one.

| After a loss, against after a win | Estimate | 95% interval |
|---|---|---|
| Accuracy (points) | -0.12 | -0.36 to +0.13 |
| Accuracy, losses and wins played equally well | -0.20 | -0.46 to +0.06 |
| Accuracy after 3+ losses in a row | -0.63 | -1.21 to -0.05 |
| Blunders per 100 moves after 3+ losses | +0.64 | +0.12 to +1.17 |

Accuracy points the same way as the result, too weakly to be seen on a sample
350 times smaller except after long streaks. On accuracy, a quick relaunch
(under 30 seconds) costs 0.37 points while waiting longer costs nothing (p =
0.013), but the result shows no such difference and the split was chosen
after looking at the data: a lead, not a finding.

## How to read it

- **A loss is compared with a win, not with nothing.** The design cannot say
  how much of the gap is a drop after a loss and how much a lift after a win.
  The game after a draw (-0.003, -0.009 to +0.003) sits closer to the win, and
  in raw means games after a loss land on their expectation while games after
  a win beat it by about one point of percentage.
- **It is mostly not a bad day.** A bad day would last through a break of a
  few hours, and most of the effect does not.
- **Active players only.** A player needed 20 rated games in September and
  October 2026, and players are found through their games. They were sampled
  on those two months; the earlier months add their games, and they played
  less the further back.
- **A trait averaged over the window.** A player's tilt may change over time;
  the estimates average it, and the split in alternate months does not test
  that change.
- **The rating before a game is reconstructed** from the player's previous game
  in the same pool, since chess.com gives the rating after each game.
- **The wait is chosen.** Those who would have played worst may be the ones
  who stop, which would make every estimate smaller than the effect on
  everyone.

Every estimate is in [tables/](tables/).
