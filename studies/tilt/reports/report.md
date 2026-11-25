# Tilt: is the game after a loss worse? chess.com, September-October 2026

## The question

After a loss, does the next game go worse? And does it matter whether the
player starts it 30 seconds later or 10 minutes later?

Every online player believes in tilt, and the naive comparison seems easy:
take games played right after a loss and see whether they are worse. It
mixes three things. Players who start another game right after a loss are not
a random sample of players or of moments. A loss is often a symptom of a bad
day rather than its cause. And late games in a long session may be worse for
everybody, whatever the last result. The [README](../README.md) gives the
design that separates these. In short, each player is compared with
themselves, and a game after a loss is compared with a game after a win at
the same rank in the session.

## The sample

324 chess.com players, 36 in each 200-point band from 400 to 2199, with every
live game they finished in September and October 2026: 153,360 games in all.
Of these, 128,700 are scorable (rated standard chess at blitz or rapid, at
least 20 plies). Stockfish 19 re-analysed 18,654 of them at depth 12, a run of
up to 60 consecutive games per player.

Sessions are short and dense. 71% of the games follow another one by less
than 30 minutes, across 38,767 sessions. The median wait between two games
of a session is 14 seconds, and 40% of the games start less than 10 seconds
after the previous one ended.

| Wait before the game | <10 s | 10-30 s | 30 s-2 min | 2-10 min | 10-30 min |
|---|---|---|---|---|---|
| Share of games in a session | 40% | 23% | 15% | 13% | 9% |

Most of the players play rapid more than blitz (241 against 83), so the
rapid games carry most of the weight.

To read accuracy differences, a unit helps. Across players in this sample,
one point of accuracy separates about 350 rating points at rapid and 390 at
blitz. This is a slope across players, so it gives an order of magnitude,
not a conversion.

## A loss does not make the next game worse

| After a loss, against after a win | Estimate | 95% interval | Games |
|---|---|---|---|
| Accuracy (points) | +0.03 | -0.21 to +0.28 | 11,596 |
| Blunders per 100 moves | +0.06 | -0.16 to +0.28 | 11,596 |
| Accuracy, losses and wins played equally well | -0.05 | -0.31 to +0.20 | 10,488 |
| Score minus Elo expectation | +0.005 | -0.004 to +0.014 | 91,449 |

**The game after a loss is played as well as the game after a win.** The
interval is narrow: it rules out a drop of more than about 0.2 points of
accuracy, which is less than 100 rating points on the scale above. The raw
means already say so: 85.7 after a loss, 85.9 after a win.

**Form does not explain this away.** Holding the previous game's own accuracy
fixed, the comparison is between losses and wins that were played equally
well. The estimate barely moves (-0.05). The previous game's accuracy hardly
predicts the next one's within a player (-0.02 per point, p = 0.08), so the
"bad day" that could fake tilt does not show up from one game to the next
either.

**The result against expectation shows nothing either.** It is biased upwards
after a loss, as the README explains, so a small positive estimate is what
no effect would look like.

**The breakdowns agree.** The effect is close to zero in each rating group
(400-999: +0.08, 1000-1599: +0.06, 1600-2199: -0.02) and at both cadences
(blitz +0.13, rapid -0.01). None of these is significant.

![Accuracy](figures/accuracy.png)

**Losing streaks are the one place where a drop might hide.** After three
losses in a row or more, accuracy is 0.36 points lower than after a win
(-0.93 to +0.21) and the blunder rate 0.38 per 100 moves higher (-0.13 to
+0.89). Neither is significant, and these games are fewer, but both point the
same way.

| Losses in a row | 1 | 2 | 3+ |
|---|---|---|---|
| Accuracy | +0.13 | -0.09 | -0.36 |
| Blunders per 100 moves | -0.06 | +0.27 | +0.38 |

## The wait: quick relaunches against a break

The study asked whether the wait matters, 30 seconds against 10 minutes. Five
wait bins each have wide intervals, but they line up: the effect of a loss on
accuracy is slightly negative when the next game starts within 30 seconds,
and positive when the player waits longer.

| Wait after a loss | Accuracy against after a win | 95% interval |
|---|---|---|
| Under 30 s | -0.21 | -0.53 to +0.10 |
| 30 s or more | +0.39 | +0.01 to +0.78 |
| Difference | +0.61 | +0.11 to +1.10 |

The difference is significant (p = 0.016), and blunders move the other way
(+0.23 after a quick relaunch, -0.17 after a break, difference p = 0.07). The
comparison is the right one: a loss followed by a break is compared with a
win followed by a break, so the wait itself is controlled.

Three reasons to read it with care:

- **The split was added after the five bins were seen.** 30 seconds is the
  figure of the question, but the test was not planned before the data, and
  the study runs many tests. The true p-value is higher than 0.016.
- **Neither side is clearly different from zero on its own.** A quick
  relaunch after a loss costs at most half a point of accuracy, and possibly
  nothing.
- **The wait is chosen, not assigned.** A player who takes a break after a
  loss and comes back may be the one who was not upset. Those who would have
  played badly may stop the session instead, and a loss does make players
  stop more often (below). This is a difference between situations, not
  evidence that waiting helps.

## What a loss does change: the pace

A loss leaves accuracy alone, but it changes how the player plays on. All
three measures below are strongly significant (p < 0.001).

| After a loss, against after a win | Estimate | 95% interval |
|---|---|---|
| Plays another game in the session | -4.7 points | -7.0 to -2.4 |
| Wait before the next game | 34% shorter | 27% to 40% |
| Time spent per move in that game | 4.4% less | 3.5% to 5.2% |

**More players stop, and those who go on go faster.** After a loss, the
chance of playing on falls by 4.7 points. When the player does play on, the
next game starts a third sooner. The game itself is played faster: 4.4% less
time per move. That holds at every wait, in every rating group and at both
cadences (3% at blitz, 5% at rapid), and it grows with the streak: 4.0% after
one loss, 4.5% after two, 6.5% after three or more.

![Time per move](figures/log_think.png)

This is the visible part of tilt: a quicker hand on the "new game" button and
on the moves. But it does not cost accuracy, and the quick relaunch is not
specific to losses. After a draw, players also start the next game sooner
(13% shorter wait) and move faster (3.1%). Part of the contrast may come from
the reference: after a win, players may take their time.

## Limits

- **Active players only.** A player needed at least 20 scorable games in two
  months, and players are found through their games, which favours those who
  play a lot. These are the players who have sessions, but the results do not
  describe the occasional player.
- **One site, one window.** chess.com, September and October 2026, mostly
  rapid.
- **Accuracy is a coarse measure of one game.** It is computed at depth 12
  after the opening, on the player's own moves. A tilted player might choose
  worse plans without making worse moves by this measure. Blunders, the
  cruder signal, agree with it.
- **The engine saw one run of up to 60 games per player.** Accuracy rests on
  11,596 games played right after another one; time per move and the
  behaviour measures use all of them.

## In one paragraph

On chess.com, the game played right after a loss is as accurate as the game
played right after a win, for the same player at the same point of a session:
the difference is under 0.2 points of accuracy at worst, and zero at best
guess. A loss changes the pace, not the quality. Players stop more often,
those who go on start the next game a third sooner and spend 4% less time per
move. A quick relaunch after a loss may cost a little accuracy compared with
a break, and three losses in a row may cost a little more. Neither is
established, and players who take a break choose to.

Every estimate is in [tables/](tables/), and each outcome has its figure in
[figures/](figures/).
