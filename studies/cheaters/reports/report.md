# Cheaters: what they cost honest players, chess.com and Lichess, July 2026

## In short

- **Meeting one is common.** 1.7% of the games our chess.com players played in
  July 2026 were against an account closed for cheating since, 1.1% on Lichess.
  88% of chess.com players and 81% of Lichess players met at least one in the
  month.
- **They win a little more than they should.** Against them our players scored
  4 to 7 points of percentage below the Elo expectation. Against everyone else,
  as expected.
- **Few points come back: about 15% on both sites.** chess.com gives back half
  the points when it bans within a week of the game, a sixth between one week
  and a month, almost nothing after; the median ban comes 38 days after the
  game. Lichess refunds only games from the 5 days before the ban.
- **The impact on a rating is negligible.** A rating corrects itself: points
  lost to a cheater come back against honest opponents. At any moment, a
  player's rating is **about half a point** lower than it would be without
  cheaters: 0.4 on chess.com, 0.6 on Lichess.
- **Rapid has the most.** About one rapid game in 45 is against a future-banned
  account on both sites, against one in 65 at bullet and blitz on chess.com
  and one in 120 on Lichess. There they also win more, and get banned faster,
  so more points come back; the rating still lacks about 1 point.

The two sites differ in how they refund, not in what it costs their players.

![Summary](figures/summary.png)

The [README](../README.md) gives the design. In short: 324 players per site,
12 in each (cadence, 200-point band) stratum, every rated game they played in
July 2026; the status of each of their opponents read in December 2026; the
refunds read in their ratings until the end of November (chess.com) or August
(Lichess, whose refunds only cover 5 days).

## The data

| | chess.com | Lichess |
|---|---|---|
| Players | 324 | 324 |
| Rated games in July 2026 | 127,208 | 113,671 |
| Games per player in the month (mean) | 393 | 351 |
| Opponents whose status was read | 107,817 | 137,606 (July and August) |
| Banned since for cheating | 1,838 (`closed:fair_play_violations`) | 1,515 (`tosViolation`) |

Our players are active: they play about a dozen games a day. That comes from
the way they are found, through the games of other players, and makes the
monthly numbers larger than for an occasional player; the share of games and
the lasting effect on the rating do not depend on it.

## How often you meet a cheater

| Site | Games against a future-banned account | 95% interval | Players who met one in July | Banned opponents per player |
|---|---|---|---|---|
| chess.com | 1.70% | 1.55-1.91 | 88% | 6.1 |
| Lichess | 1.11% | 1.00-1.24 | 81% | 3.4 |

It is highest at rapid on both sites (see [By cadence](#by-cadence)). By level
it barely moves (table `prevalence.csv`).

On Lichess, another 2.7% of the games were against accounts closed without a
cheating mark (by their owner, or by the moderators for another reason). Some
may be cheaters who closed their account themselves; counted as cheaters, they
would put Lichess above chess.com. On chess.com, accounts closed for another
reason are 1.4% of the games.

## What they cost in each game

| Site | Opponent | Games | Score | Elo expectation | Difference | 95% interval |
|---|---|---|---|---|---|---|
| chess.com | future banned | 2,155 | 45.5% | 49.8% | -4.4 | -6.5 to -2.3 |
| chess.com | everyone else | 124,971 | 50.3% | 50.1% | +0.2 | -0.1 to +0.4 |
| Lichess | future banned | 1,259 | 45.7% | 52.4% | -6.7 | -9.1 to -3.9 |
| Lichess | everyone else | 112,412 | 52.1% | 51.7% | +0.4 | +0.2 to +0.7 |

A future-banned opponent wins a little more than the ratings predict, much less
than an engine would. Their rating is already inflated by earlier games, so the
expectation already favours them, and a banned account did not necessarily
cheat in every game. On each site it costs about 0.6 (chess.com) to 1.1
(Lichess) rating points per game against them, and **about 4 points per player
over the month** before refunds (chess.com -4.2, interval -6.7 to -1.7;
Lichess -4.3, -7.3 to -1.8). One player in six on chess.com, one in ten on
Lichess, lost 20 points or more to them in July.

## How many points come back

| Site | Losses to a banned player | Points lost | Refunded | 95% interval |
|---|---|---|---|---|
| chess.com | 958 | 8,144 | 15.8% | 12.6-19.0 |
| Lichess | 619 | 4,726 | 15.2% | 10.7-19.9 |

The share is the same, for different reasons.

**chess.com refunds when it bans fast.** The refund shows in the first game the
victim plays after the cheater's last login, and nowhere else (it is measured
there, minus the same measurement one game earlier, which sets the noise).

| Last game against them to their ban | Losses | Refunded | 95% interval |
|---|---|---|---|
| 0-7 days | 179 | 50% | 42-57 |
| 7-30 days | 275 | 15% | 10-21 |
| 30-90 days | 334 | 4% | 1-7 |
| more than 90 days | 170 | 4% | 1-7 |

The ban comes a median 38 days after the game (a quarter within 12 days, a
quarter after 87); 19% come within a week, 24% after three months. Even when
the ban is quick, only half the points come back: chess.com says it adjusts
ratings only for games its review finds were not clean, which fits a cheater
who did not cheat in every game.

**Lichess refunds only the last 5 days.** Its code refunds, one minute after
the mark, the games the cheater started in the 5 days before, to opponents who
were not provisional, with a cap. The refunds we see come a median 0.9 days
after the game (90% within 4 days). A cheater marked later than that gives
nothing back. The share is highest at the top (24% for 2000-2599, 6% for
800-1399): cheaters may be caught faster there, and provisional ratings, which
are never refunded, are more common at the bottom.

By cadence, rapid gets the most back on both sites, about a quarter, and
bullet the least (see [By cadence](#by-cadence)).

## Does it change your rating?

Barely. A rating that sits Δ points below a player's strength makes them score
above expectation against honest opponents, and gains back about
K × Δ × ln 10 / 1600 points per game, where K is the change for a result one
full point away from expectation (16.0 on chess.com, 11.5 on Lichess,
measured in these games). Points lost to cheaters keep coming back that way,
so the rating does not drift down: it settles where the losses and the
recovery balance. That deficit does not depend on how much one plays.

| Site | Before refunds | After refunds | 95% interval (after) |
|---|---|---|---|
| chess.com | 0.46 | 0.39 | 0.16-0.63 |
| Lichess | 0.75 | 0.63 | 0.26-1.07 |

In rating points a player lacks at any moment. The same number, by level, is
in `net_cost.csv`: it never goes above 1.5 points. By cadence it reaches about
1 point at rapid (next section).

## By cadence

Here each game counts in the cadence it was played at: a player has one
rating per cadence, and many play more than one.

| Site | Cadence | Games | Against a future-banned account | 95% interval | Score minus expectation | Refunded | Points lacking |
|---|---|---|---|---|---|---|---|
| chess.com | bullet | 61,217 | 1.60% | 1.47-1.74 | -2.7 | 9% | 0.3 |
| chess.com | blitz | 41,041 | 1.39% | 1.24-1.54 | -2.3 | 17% | 0.1 |
| chess.com | rapid | 24,950 | 2.44% | 1.87-3.22 | -9.1 | 26% | 1.1 |
| Lichess | bullet | 50,432 | 0.78% | 0.68-0.89 | -7.2 | 4% | 0.7 |
| Lichess | blitz | 36,442 | 0.85% | 0.74-0.96 | -3.2 | 11% | 0.2 |
| Lichess | rapid | 26,797 | 2.08% | 1.72-2.49 | -8.2 | 25% | 1.1 |

![By cadence](figures/by_cadence.png)

**Rapid has the most cheaters, on both sites.** About one game in 45 at rapid,
against one in 65 at bullet and blitz on chess.com and one in 120 on Lichess.
The gap with the other cadences is well outside the intervals. Rapid leaves
time to copy moves from an engine on another screen; bullet does not. On
chess.com bullet is not lower than blitz, on Lichess bullet and blitz are
alike.

**At rapid they also win more.** Our players score 8 to 9 points of
percentage below expectation against them, against 2 to 3 at bullet and
blitz on chess.com, where the intervals touch zero. Lichess bullet is the
exception (-7.2, interval -11.9 to -2.3), on few games.

**At rapid more points come back**, a quarter on both sites, against 4 to 9%
at bullet. On chess.com rapid cheaters are banned faster: a median 29 days
after the game, against 38 at bullet and 47 at blitz, and 23% within a week
against 16 to 19%. Since chess.com refunds mostly fast bans, that explains
part of the gap.

**The rating lacks about 1 point at rapid**, on both sites (95% interval
0.6-1.7 on chess.com, 0.3-2.0 on Lichess), and under 1 point at bullet and
blitz. More cheaters and bigger losses weigh more than the larger refunds.

## Limits

- **Only cheaters who were caught are counted.** Exposure is a lower bound,
  and a site that catches more cheaters looks like it has more.
- **Bans after December 2026 are missed.** On chess.com 5% of the bans we see
  came after the end of November, so more are still to come for July's
  opponents.
- **Lichess `tosViolation` also covers boosting and sandbagging**, chess.com's
  `fair_play_violations` only cheating.
- **The chess.com ban date is the cheater's last login**, the last moment the
  account was open. The refunds sit exactly there, which supports it.
- **The chess.com refund is measured from ratings after each game.** A change
  is explained by the result to within half a point in 98% of games, so a
  refund of a few points is visible, but two refunds landing in the same game
  are not told apart; the placebo one game earlier removes their average.
- **The lasting deficit is an order of magnitude.** It assumes the losses are
  spread over time and the other opponents fairly rated.
- **Levels are only roughly comparable across sites** (Lichess bands are 400
  points higher).

## Tables

In [tables/](tables/): `prevalence.csv`, `results_vs_flagged.csv`,
`refunds.csv`, `refunds_by_lag.csv`, `net_cost.csv`, `by_cadence.csv`,
`timing.csv`, `rating_jumps.csv`, `summary.json`.
