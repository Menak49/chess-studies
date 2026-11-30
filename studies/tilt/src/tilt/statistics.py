"""Within-player regressions with standard errors clustered by player.

Every model of the study compares a player with themselves: a fixed effect per
(player, time control) absorbs everything stable about who plays and at which
clock, so the coefficients only use the variation between one player's games.
The fixed effects are removed by demeaning inside each group, which gives the
same slopes as a dummy per group without building a design with hundreds of
columns.

Errors are clustered by player: one player's games are not independent of each
other, and a day of bad form spreads over many of them.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


@dataclass(frozen=True)
class Fit:
    names: tuple[str, ...]
    coefficients: np.ndarray
    covariance: np.ndarray
    observations: int
    clusters: int

    @property
    def standard_errors(self) -> np.ndarray:
        return np.sqrt(np.clip(np.diag(self.covariance), 0.0, None))

    @property
    def degrees_of_freedom(self) -> int:
        return max(self.clusters - 1, 1)

    def estimate(self, name: str) -> "Estimate":
        weights = np.zeros(len(self.names))
        weights[self.names.index(name)] = 1.0
        return self.contrast(weights)

    def contrast(self, weights: np.ndarray) -> "Estimate":
        value = float(weights @ self.coefficients)
        std_error = float(np.sqrt(max(weights @ self.covariance @ weights, 0.0)))
        return Estimate.build(value, std_error, self.degrees_of_freedom)

    def wald_p_value(self, names: list[str]) -> float:
        """p-value of the joint hypothesis that the named coefficients are all zero."""
        index = [self.names.index(name) for name in names]
        restrictions = np.zeros((len(index), len(self.names)))
        restrictions[np.arange(len(index)), index] = 1.0
        difference = restrictions @ self.coefficients
        middle = restrictions @ self.covariance @ restrictions.T
        statistic = float(difference @ np.linalg.pinv(middle) @ difference) / len(index)
        return float(stats.f.sf(statistic, len(index), self.degrees_of_freedom))


@dataclass(frozen=True)
class Estimate:
    value: float
    std_error: float
    ci_low: float
    ci_high: float
    p_value: float

    @classmethod
    def build(cls, value: float, std_error: float, df: int) -> "Estimate":
        critical = float(stats.t.ppf(0.975, df=df))
        p_value = float(2 * stats.t.sf(abs(value / std_error), df=df)) if std_error > 0 else float("nan")
        return cls(value, std_error, value - critical * std_error, value + critical * std_error, p_value)


def demean(frame: pd.DataFrame, columns: list[str], group: str) -> pd.DataFrame:
    """Each column minus its mean inside `group`."""
    means = frame.groupby(group, observed=True)[columns].transform("mean")
    return frame[columns] - means


def within_fit(
    frame: pd.DataFrame,
    outcome: str,
    regressors: list[str],
    *,
    group: str = "fe_group",
    cluster: str = "username",
    weight: str | None = None,
) -> Fit:
    """Least squares of `outcome` on `regressors` with a fixed effect per `group`.

    `weight`, if given, must be constant inside each group (a per-player weight
    is); demeaning then stays exact. Groups with a single row carry no
    within-group information and drop out of the fit by construction.
    """
    columns = [outcome, *regressors]
    # Only the columns the fit reads: the frame can hold millions of rows.
    needed = list(dict.fromkeys([*columns, group, cluster, *([weight] if weight else [])]))
    data = frame[needed].dropna(subset=columns)
    sizes = data.groupby(group, observed=True)[outcome].transform("size")
    data = data[sizes > 1]
    centred = demean(data, columns, group)

    # A regressor that never varies inside a group (a rank never reached, say)
    # is all zeros after demeaning; it is dropped rather than left singular.
    kept = [name for name in regressors if np.abs(centred[name].to_numpy()).max() > 1e-12]
    design = centred[kept].to_numpy(dtype=float)
    response = centred[outcome].to_numpy(dtype=float)
    weights = np.ones(len(data)) if weight is None else data[weight].to_numpy(dtype=float)

    gram_inverse = np.linalg.pinv((design * weights[:, None]).T @ design)
    coefficients = gram_inverse @ (design * weights[:, None]).T @ response
    residuals = response - design @ coefficients

    codes, uniques = pd.factorize(data[cluster], sort=False)
    scores = design * (weights * residuals)[:, None]
    per_cluster = np.zeros((len(uniques), design.shape[1]))
    np.add.at(per_cluster, codes, scores)
    meat = per_cluster.T @ per_cluster

    n_obs, n_clusters = len(data), len(uniques)
    n_params = design.shape[1]
    correction = (n_clusters / max(n_clusters - 1, 1)) * ((n_obs - 1) / max(n_obs - n_params, 1))
    covariance = gram_inverse @ meat @ gram_inverse * correction
    return Fit(tuple(kept), coefficients, covariance, n_obs, n_clusters)
