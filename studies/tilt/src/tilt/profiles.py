"""Do some players tilt and others not? The loss effect player by player.

The other models give the average effect of a loss. Here the same comparison
(after a loss against after a win, with the same controls) is fitted on each
player alone, which gives one estimate per player with its standard error,
clustered by session.

One player's estimate is mostly noise: even a few thousand games leave an
error larger than the differences between players. So the study does
not label players from their own estimate. It asks three questions the noise
cannot fake:

* Do the estimates spread more than their errors allow? A random-effects
  model (DerSimonian-Laird) splits their spread into noise and a true spread
  between players, `tau`.
* Does a player's effect in one half of the window predict it in the other?
  The halves alternate months (the first, third, fifth... against the second,
  fourth, sixth...), so both span the whole window; they are different games,
  so a correlation between them can only come from a stable trait.
* What goes with a stronger effect? A meta-regression of the estimates on
  the player's cadence, rating and volume of play.

Each estimate is also shrunk towards the mean in proportion to its noise,
which gives each player a probability that their true effect is below zero.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from tilt import config
from tilt.analysis import CONTROLS, EffectRow, rank_columns, session_sample
from tilt.statistics import Estimate, within_fit

#: A player enters when they have at least this many games after a loss and
#: as many after a win, over the window and over one half of it.
MIN_GAMES_EACH = 30
MIN_GAMES_EACH_HALF = 20

#: The outcomes read per player: the result, and the time spent per move.
PROFILE_OUTCOMES = ("surplus", "log_think")

#: A probability above this is read as a clear sign, either way.
CLEAR = 0.9

#: The reliability a player's estimate would need to be read on its own.
TARGET_RELIABILITY = 0.8

#: (players are grouped on, outcome measured in the other half).
CROSS_PAIRS = (("surplus", "surplus"), ("log_think", "log_think"), ("log_think", "surplus"))

TERCILES = ("most", "middle", "least")


HALVES = ("odd months", "even months")


def with_half(frame: pd.DataFrame) -> pd.DataFrame:
    """The frame with each game's half of the window: alternate months.

    Archives are monthly in the site's time, so a few games of the last night
    fall on the next month in UTC; outside the window, they get no half.
    """
    month = pd.to_datetime(frame["start"], unit="s", utc=True).dt.strftime("%Y-%m")
    halves = {str(month): HALVES[index % 2] for index, month in enumerate(config.WINDOW)}
    return frame.assign(half=month.map(halves))


def _player_fit(cell: pd.DataFrame, outcome: str) -> Estimate | None:
    cell = cell.copy()
    # Clustered by session: one player is one cluster otherwise.
    cell["username"] = cell["username"] + "#" + cell["session"].astype(str)
    regressors = ["after_loss", "after_draw", *rank_columns(cell), *CONTROLS]
    try:
        fit = within_fit(cell, outcome, regressors)
    except (ValueError, np.linalg.LinAlgError):
        return None
    if "after_loss" not in fit.names or fit.clusters < 10:
        return None
    estimate = fit.estimate("after_loss")
    if not np.isfinite(estimate.std_error) or estimate.std_error <= 0:
        return None
    return estimate


def player_effects(frame: pd.DataFrame, outcome: str, min_each: int = MIN_GAMES_EACH) -> pd.DataFrame:
    """One row per player: the loss effect on `outcome` and its standard error."""
    sample = session_sample(frame, outcome)
    rows = []
    for username, cell in sample.groupby("username"):
        losses = int(cell["after_loss"].sum())
        wins = int((cell["previous_result"] == "win").sum())
        if losses < min_each or wins < min_each:
            continue
        estimate = _player_fit(cell, outcome)
        if estimate is None:
            continue
        rows.append({"username": username, "estimate": estimate.value,
                     "std_error": estimate.std_error, "games": len(cell)})
    return pd.DataFrame(rows, columns=["username", "estimate", "std_error", "games"])


@dataclass(frozen=True)
class Spread:
    """The random-effects reading of a set of per-player estimates."""

    players: int
    mean: float
    mean_std_error: float
    tau: float
    q: float
    p_value: float

    @property
    def tau2(self) -> float:
        return self.tau ** 2

    def third_means(self) -> tuple[float, float]:
        """The mean true effect of the most and the least affected third, if normal.

        The thirds of the noisy estimates mix players across thirds and so
        understate the gap; these are the thirds of the true effects.
        """
        cut = stats.norm.ppf(2 / 3)
        offset = self.tau * float(stats.norm.pdf(cut)) * 3
        return self.mean - offset, self.mean + offset

    @property
    def share_negative(self) -> float:
        """Share of players whose true effect is below zero, if effects are normal."""
        if self.tau == 0:
            return float(self.mean < 0)
        return float(stats.norm.cdf(-self.mean / self.tau))


def spread(effects: pd.DataFrame) -> Spread:
    """DerSimonian-Laird: the mean effect and the true spread between players."""
    weights = 1.0 / effects["std_error"] ** 2
    fixed_mean = float((weights * effects["estimate"]).sum() / weights.sum())
    q = float((weights * (effects["estimate"] - fixed_mean) ** 2).sum())
    count = len(effects)
    scale = float(weights.sum() - (weights ** 2).sum() / weights.sum())
    tau2 = max(0.0, (q - (count - 1)) / scale) if scale > 0 else 0.0
    random_weights = 1.0 / (effects["std_error"] ** 2 + tau2)
    mean = float((random_weights * effects["estimate"]).sum() / random_weights.sum())
    return Spread(count, mean, float(np.sqrt(1.0 / random_weights.sum())), float(np.sqrt(tau2)), q,
                  float(stats.chi2.sf(q, count - 1)))


def shrink(effects: pd.DataFrame, reading: Spread) -> pd.DataFrame:
    """Each estimate pulled towards the mean in proportion to its noise.

    `reliability` is the share of an estimate's variance that is the player
    rather than noise; `p_negative` is the probability that the player's true
    effect is below zero, given the spread between players.
    """
    # A floor keeps the ranking when no spread is found, instead of ties.
    tau2 = max(reading.tau2, 1e-12)
    reliability = tau2 / (tau2 + effects["std_error"] ** 2)
    shrunk = reading.mean + reliability * (effects["estimate"] - reading.mean)
    posterior_sd = np.sqrt(reliability) * effects["std_error"]
    return effects.assign(reliability=reliability, shrunk=shrunk, posterior_sd=posterior_sd,
                          p_negative=stats.norm.cdf(-shrunk / posterior_sd))


def spread_row(outcome: str, effects: pd.DataFrame) -> dict[str, object]:
    reading = spread(effects)
    shrunk = shrink(effects, reading)
    median_games = float(effects["games"].median())
    median_variance = float(effects["std_error"].median() ** 2)
    # Errors shrink with the square root of the games: the games a median
    # player would need for the target reliability.
    needed = (median_games * median_variance * TARGET_RELIABILITY
              / ((1 - TARGET_RELIABILITY) * reading.tau2)) if reading.tau2 > 0 else float("inf")
    return {
        "outcome": outcome,
        "players": reading.players,
        "mean": round(reading.mean, 4),
        "mean_std_error": round(reading.mean_std_error, 4),
        "tau": round(reading.tau, 4),
        "median_std_error": round(float(effects["std_error"].median()), 4),
        "q": round(reading.q, 1),
        "p_value": float(f"{reading.p_value:.3g}"),
        "share_negative": round(reading.share_negative, 3),
        "most_third_mean": round(reading.third_means()[0], 4),
        "least_third_mean": round(reading.third_means()[1], 4),
        "median_reliability": round(float(shrunk["reliability"].median()), 3),
        "clearly_negative": int((shrunk["p_negative"] > CLEAR).sum()),
        "clearly_positive": int((shrunk["p_negative"] < 1 - CLEAR).sum()),
        "median_games": int(median_games),
        "games_needed": int(round(needed)) if np.isfinite(needed) else -1,
    }


def half_effects(frame: pd.DataFrame, outcome: str) -> dict[str, pd.DataFrame]:
    """The per-player effects in each half of the window."""
    frame = with_half(frame)
    return {
        half: player_effects(cell, outcome, MIN_GAMES_EACH_HALF)
        for half, cell in frame.groupby("half")
    }


def correlation(first: pd.Series, second: pd.Series, count: int | None = None) -> dict[str, float]:
    """Pearson correlation with a Fisher interval on `count` independent units."""
    count = len(first) if count is None else count
    value = float(np.corrcoef(first, second)[0, 1])
    error = 1.0 / np.sqrt(max(count - 3, 1))
    centre = np.arctanh(value)
    return {"players": count, "correlation": round(value, 3),
            "ci_low": round(float(np.tanh(centre - 1.96 * error)), 3),
            "ci_high": round(float(np.tanh(centre + 1.96 * error)), 3),
            "p_value": round(float(2 * stats.norm.sf(abs(centre) / error)), 4)}


def half_split(halves: dict[str, dict[str, pd.DataFrame]]) -> list[dict[str, object]]:
    """How far a player's effect in one half predicts it in the other.

    For two different outcomes, each is read in a different half, both ways,
    and the two correlations are pooled: reading both in the same games would
    let one game's luck move both.
    """
    rows = []
    for first, second in CROSS_PAIRS:
        parts = sorted(halves[first])
        if len(parts) != 2:
            continue
        orders = [(parts[0], parts[1])] if first == second else [(parts[0], parts[1]),
                                                                  (parts[1], parts[0])]
        pairs = []
        for half_a, half_b in orders:
            left = halves[first][half_a][["username", "estimate"]]
            right = halves[second][half_b][["username", "estimate"]]
            pairs.append(left.merge(right, on="username", suffixes=("_a", "_b")))
        joined = pd.concat(pairs)
        # Both orders hold mostly the same players: the interval counts each
        # player once, not each pair.
        result = correlation(joined["estimate_a"], joined["estimate_b"],
                             count=int(joined["username"].nunique()))
        rows.append({"grouped_on": first, "measured": second, **result})
    return rows


def terciles(effects: pd.DataFrame, cadence: pd.Series) -> pd.Series:
    """Each player's third of the shrunk effect, among players of their cadence.

    Inside a cadence, since bullet players have less time to save and would
    otherwise fill the bottom third of any speed-up ranking. `most` is the
    third with the most negative effect: the most tilted, or the fastest.
    """
    shrunk = shrink(effects, spread(effects)).set_index("username")["shrunk"]
    frame = pd.DataFrame({"shrunk": shrunk, "cadence": cadence.reindex(shrunk.index)})
    ranks = frame.groupby("cadence")["shrunk"].rank(pct=True, method="first")
    return pd.cut(ranks, [0, 1 / 3, 2 / 3, 1], labels=list(TERCILES)).astype(str)


def cross_half_groups(frame: pd.DataFrame, halves: dict[str, dict[str, pd.DataFrame]]) -> list[EffectRow]:
    """The loss effect in one half, by the player's third in the other half.

    Each game is given the group its player fell in during the other half, so
    its own luck played no part in the grouping. One fit per pair, errors
    clustered by player.
    """
    frame = with_half(frame)
    cadence = frame.groupby("username")["player_cadence"].first()
    rows: list[EffectRow] = []
    for grouped_on, measured in CROSS_PAIRS:
        parts = sorted(halves[grouped_on])
        if len(parts) != 2:
            continue
        groups = {half: terciles(halves[grouped_on][half], cadence) for half in parts}
        sample = session_sample(frame, measured)
        sample = sample[sample["half"].isin(parts)].copy()
        other = {parts[0]: parts[1], parts[1]: parts[0]}
        sample["group"] = [
            groups[other[half]].get(username)
            for half, username in zip(sample["half"], sample["username"])
        ]
        sample = sample.dropna(subset=["group"])
        terms = {}
        for index, label in enumerate(TERCILES):
            name = f"loss_tercile_{index}"
            sample[name] = (sample["group"] == label).astype(float) * sample["after_loss"]
            terms[name] = label
        regressors = [*terms, "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, measured, regressors, weight="player_weight")
        model = f"grouped on {grouped_on}"
        rows += [EffectRow(model, measured, label, fit.estimate(name), fit.observations, fit.clusters)
                 for name, label in terms.items() if name in fit.names]
        first, last = "loss_tercile_0", f"loss_tercile_{len(TERCILES) - 1}"
        if {first, last} <= set(fit.names):
            weights = np.zeros(len(fit.names))
            weights[fit.names.index(first)] = 1.0
            weights[fit.names.index(last)] = -1.0
            rows.append(EffectRow(model, measured, "most minus least", fit.contrast(weights),
                                  fit.observations, fit.clusters))
    return rows


def player_traits(frame: pd.DataFrame) -> pd.DataFrame:
    """What is known of each player before any tilt: cadence, rating, how they play."""
    sessions = frame.groupby(["username", "session"]).size().groupby("username").mean()
    traits = frame.groupby("username").agg(cadence=("player_cadence", "first"),
                                           rating=("player_rating", "first"),
                                           window_games=("game_id", "size"))
    traits["games_per_session"] = sessions
    return traits


def traits(effects: pd.DataFrame, player: pd.DataFrame) -> list[dict[str, object]]:
    """Meta-regression of the per-player effects on the player's traits.

    Weighted by the inverse of each estimate's noise plus the true spread, as
    a random-effects model weighs them; errors robust to a wrong weight.
    """
    reading = spread(effects)
    data = effects.merge(player, left_on="username", right_index=True)
    design = pd.DataFrame({
        "intercept": 1.0,
        "bullet (vs blitz)": (data["cadence"] == "bullet").astype(float),
        "rapid (vs blitz)": (data["cadence"] == "rapid").astype(float),
        "rating (per 500, from 1300)": (data["rating"] - 1300) / 500,
        "games (per doubling)": np.log2(data["window_games"] / data["window_games"].median()),
        "games per session (per doubling)": np.log2(data["games_per_session"]
                                                    / data["games_per_session"].median()),
    })
    matrix = design.to_numpy(dtype=float)
    weights = 1.0 / (data["std_error"].to_numpy() ** 2 + reading.tau2)
    response = data["estimate"].to_numpy()
    bread = np.linalg.inv((matrix * weights[:, None]).T @ matrix)
    coefficients = bread @ (matrix * weights[:, None]).T @ response
    residuals = response - matrix @ coefficients
    scores = matrix * (weights * residuals)[:, None]
    count, size = matrix.shape
    covariance = bread @ (scores.T @ scores) @ bread * count / max(count - size, 1)
    rows = []
    for index, name in enumerate(design.columns):
        estimate = Estimate.build(float(coefficients[index]), float(np.sqrt(covariance[index, index])),
                                  count - size)
        rows.append({"term": name, "estimate": round(estimate.value, 4),
                     "std_error": round(estimate.std_error, 4), "ci_low": round(estimate.ci_low, 4),
                     "ci_high": round(estimate.ci_high, 4), "p_value": round(estimate.p_value, 4),
                     "players": count})
    return rows


@dataclass
class Profiles:
    """Everything the report reads about players' profiles."""

    spread: pd.DataFrame
    half_split: pd.DataFrame
    cross_half: list[EffectRow]
    traits: pd.DataFrame
    players: pd.DataFrame


def profiles(frame: pd.DataFrame) -> Profiles:
    spread_rows, trait_rows, players = [], [], []
    halves = {}
    player = player_traits(frame)
    for outcome in PROFILE_OUTCOMES:
        effects = player_effects(frame, outcome)
        spread_rows.append(spread_row(outcome, effects))
        trait_rows += [{"outcome": outcome, **row} for row in traits(effects, player)]
        shrunk = shrink(effects, spread(effects)).assign(outcome=outcome)
        players.append(shrunk)
        halves[outcome] = half_effects(frame, outcome)
    return Profiles(
        spread=pd.DataFrame(spread_rows),
        half_split=pd.DataFrame(half_split(halves)),
        cross_half=cross_half_groups(frame, halves),
        traits=pd.DataFrame(trait_rows),
        players=pd.concat(players).merge(player, left_on="username", right_index=True),
    )


def place(estimate: float, std_error: float, row: pd.Series) -> dict[str, float]:
    """Where one outside player falls, given the sample's spread for that outcome.

    `percentile` is the share of sampled players whose true effect is above
    the player's shrunk one, i.e. who tilt less.
    """
    tau2 = max(float(row["tau"]) ** 2, 1e-12)
    reliability = tau2 / (tau2 + std_error ** 2)
    shrunk = float(row["mean"]) + reliability * (estimate - float(row["mean"]))
    posterior_sd = float(np.sqrt(reliability) * std_error)
    return {
        "estimate": estimate, "std_error": std_error, "reliability": reliability, "shrunk": shrunk,
        "p_negative": float(stats.norm.cdf(-shrunk / posterior_sd)),
        "percentile": float(stats.norm.sf((shrunk - float(row["mean"])) / np.sqrt(tau2))),
    }
