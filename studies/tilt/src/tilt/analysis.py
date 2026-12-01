from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from tilt import config
from tilt.statistics import Estimate, Fit, within_fit

CONTROLS = ["rating_gap", "rating_drift", "white"]

OUTCOMES: dict[str, tuple[bool, str]] = {
    "surplus": (False, "score minus Elo expectation"),
    "log_think": (False, "time per move, % (100 x log)"),
    "accuracy": (True, "accuracy (points)"),
    "blunder_rate": (True, "blunders per 100 moves"),
}


def rank_columns(frame: pd.DataFrame) -> list[str]:
    names = []
    for rank in range(3, config.MAX_SESSION_RANK + 1):
        name = f"rank_{rank}"
        if rank < config.MAX_SESSION_RANK:
            frame[name] = (frame["session_rank"] == rank).astype(float)
        else:
            frame[name] = (frame["session_rank"] >= rank).astype(float)
        names.append(name)
    return names


def session_sample(frame: pd.DataFrame, outcome: str) -> pd.DataFrame:
    sample = frame[frame["in_session"] & (frame["session_rank"] >= 2)].copy()
    return sample.dropna(subset=[outcome, *CONTROLS])


def _weight(outcome: str) -> str | None:
    return None if OUTCOMES[outcome][0] else "player_weight"


@dataclass(frozen=True)
class EffectRow:
    model: str
    outcome: str
    term: str
    estimate: Estimate
    games: int
    players: int

    def as_dict(self) -> dict[str, object]:
        return {
            "model": self.model,
            "outcome": self.outcome,
            "term": self.term,
            "estimate": round(self.estimate.value, 4),
            "std_error": round(self.estimate.std_error, 4),
            "ci_low": round(self.estimate.ci_low, 4),
            "ci_high": round(self.estimate.ci_high, 4),
            "p_value": round(self.estimate.p_value, 4),
            "games": self.games,
            "players": self.players,
        }


def _rows(model: str, outcome: str, fit: Fit, terms: dict[str, str]) -> list[EffectRow]:
    return [
        EffectRow(model, outcome, label, fit.estimate(name), fit.observations, fit.clusters)
        for name, label in terms.items()
        if name in fit.names
    ]


def main_effects(frame: pd.DataFrame) -> list[EffectRow]:
    rows: list[EffectRow] = []
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome)
        if sample.empty:
            continue
        regressors = ["after_loss", "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("main", outcome, fit, {"after_loss": "loss", "after_draw": "draw"})
    return rows


def form_control(frame: pd.DataFrame) -> list[EffectRow]:
    sample = session_sample(frame, "accuracy").dropna(subset=["previous_accuracy"])
    if sample.empty:
        return []
    base = ["after_loss", "after_draw", *rank_columns(sample), *CONTROLS]
    rows = []
    for model, regressors in (("same games", base), ("+ previous accuracy", [*base, "previous_accuracy"])):
        fit = within_fit(sample, "accuracy", regressors)
        rows += _rows(model, "accuracy", fit, {"after_loss": "loss", "previous_accuracy": "previous accuracy"})
    return rows


def by_gap(frame: pd.DataFrame) -> list[EffectRow]:
    labels = [label for _, label in config.GAP_BINS]
    rows: list[EffectRow] = []
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome).dropna(subset=["gap_bin"])
        if sample.empty:
            continue
        bins, losses = [], {}
        for index, label in enumerate(labels):
            inside = (sample["gap_bin"] == label).astype(float)
            if index:
                sample[f"bin_{index}"] = inside
                bins.append(f"bin_{index}")
            sample[f"loss_bin_{index}"] = inside * sample["after_loss"]
            losses[f"loss_bin_{index}"] = label
        regressors = [*losses, *bins, "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("by gap", outcome, fit, losses)
    return rows


FAST_GAP_SECONDS = 30


def gap_contrast(frame: pd.DataFrame) -> list[EffectRow]:
    rows: list[EffectRow] = []
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome).dropna(subset=["gap_seconds"])
        if sample.empty:
            continue
        fast = (sample["gap_seconds"] < FAST_GAP_SECONDS).astype(float)
        sample["fast"] = fast
        sample["loss_fast"] = fast * sample["after_loss"]
        sample["loss_slow"] = (1 - fast) * sample["after_loss"]
        regressors = ["loss_fast", "loss_slow", "fast", "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("gap contrast", outcome, fit, {
            "loss_fast": f"under {FAST_GAP_SECONDS} s",
            "loss_slow": f"{FAST_GAP_SECONDS} s or more",
        })
        if {"loss_fast", "loss_slow"} <= set(fit.names):
            weights = np.zeros(len(fit.names))
            weights[fit.names.index("loss_slow")] = 1.0
            weights[fit.names.index("loss_fast")] = -1.0
            rows.append(EffectRow("gap contrast", outcome, "waiting minus quick",
                                  fit.contrast(weights), fit.observations, fit.clusters))
    return rows


def by_opponent(frame: pd.DataFrame) -> list[EffectRow]:
    rows: list[EffectRow] = []
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome)
        if sample.empty:
            continue
        rematch = sample["rematch"].astype(float)
        sample["is_rematch"] = rematch
        sample["loss_rematch"] = rematch * sample["after_loss"]
        sample["loss_new"] = (1 - rematch) * sample["after_loss"]
        sample["draw_rematch"] = rematch * sample["after_draw"]
        regressors = ["loss_rematch", "loss_new", "is_rematch", "after_draw", "draw_rematch",
                      *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("by opponent", outcome, fit,
                      {"loss_rematch": "same opponent", "loss_new": "new opponent"})
    return rows


def by_streak(frame: pd.DataFrame) -> list[EffectRow]:
    rows: list[EffectRow] = []
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome)
        if sample.empty:
            continue
        terms = {}
        for count in range(1, config.MAX_STREAK + 1):
            name = f"streak_{count}"
            if count < config.MAX_STREAK:
                sample[name] = (sample["loss_streak"] == count).astype(float)
                terms[name] = str(count)
            else:
                sample[name] = (sample["loss_streak"] >= count).astype(float)
                terms[name] = f"{count}+"
        regressors = [*terms, "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("by streak", outcome, fit, terms)
    return rows


def by_group(frame: pd.DataFrame) -> list[EffectRow]:
    rows: list[EffectRow] = []
    labels = [label for _, _, label in config.REPORT_GROUPS]
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome).dropna(subset=["report_group"])
        if sample.empty:
            continue
        terms = {}
        for index, label in enumerate(labels):
            name = f"loss_group_{index}"
            sample[name] = (sample["report_group"] == label).astype(float) * sample["after_loss"]
            terms[name] = label
        regressors = [*terms, "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("by rating group", outcome, fit, terms)
    return rows


def by_cadence(frame: pd.DataFrame) -> list[EffectRow]:
    rows: list[EffectRow] = []
    for outcome in OUTCOMES:
        sample = session_sample(frame, outcome)
        if sample.empty:
            continue
        terms = {}
        for cadence in config.LIVE_TIME_CLASSES:
            name = f"loss_{cadence}"
            sample[name] = (sample["time_class"] == cadence).astype(float) * sample["after_loss"]
            terms[name] = cadence
        regressors = [*terms, "after_draw", *rank_columns(sample), *CONTROLS]
        fit = within_fit(sample, outcome, regressors, weight=_weight(outcome))
        rows += _rows("by cadence", outcome, fit, terms)
    return rows


def behaviour(frame: pd.DataFrame) -> list[EffectRow]:
    data = frame[frame["session_rank"] >= 1].dropna(subset=CONTROLS).copy()
    data["continued_share"] = data["continued"].map({True: 1.0, False: 0.0})
    data["log_next_gap"] = np.log1p(data["next_gap_seconds"])
    data["lost"] = (data["result"] == "loss").astype(float)
    data["drew"] = (data["result"] == "draw").astype(float)
    ranks = []
    for rank in range(2, config.MAX_SESSION_RANK + 1):
        name = f"at_rank_{rank}"
        data[name] = (
            data["session_rank"] >= rank if rank == config.MAX_SESSION_RANK
            else data["session_rank"] == rank
        ).astype(float)
        ranks.append(name)
    rows: list[EffectRow] = []
    for outcome, label in (("continued_share", "plays on"), ("log_next_gap", "log wait before next")):
        fit = within_fit(data, outcome, ["lost", "drew", *ranks, *CONTROLS], weight="player_weight")
        rows += _rows("behaviour", label, fit, {"lost": "loss", "drew": "draw"})
    return rows


def persistence(frame: pd.DataFrame) -> list[EffectRow]:
    labels = ["in session", *[label for _, label in config.BREAK_BINS]]
    rows: list[EffectRow] = []
    for outcome in ("surplus", "log_think", "accuracy"):
        data = frame[(frame["session_rank"] >= 1) & frame["last_result"].notna()
                     & (frame["last_same_pool"] == True)].copy()  # noqa: E712
        data["context"] = np.where(data["in_session"], "in session", data["break_bin"])
        data = data.dropna(subset=[outcome, *CONTROLS, "context"])
        if data.empty:
            continue
        terms, dummies = {}, []
        for index, label in enumerate(labels):
            inside = (data["context"] == label).astype(float)
            if index:
                data[f"context_{index}"] = inside
                dummies.append(f"context_{index}")
            for result in ("loss", "draw"):
                data[f"{result}_context_{index}"] = inside * (data["last_result"] == result)
            terms[f"loss_context_{index}"] = label
        draws = [f"draw_context_{index}" for index in range(len(labels))]
        regressors = [*terms, *draws, *dummies, *rank_columns(data), *CONTROLS]
        fit = within_fit(data, outcome, regressors, weight=_weight(outcome))
        rows += _rows("persistence", outcome, fit, terms)
        first, last = "loss_context_0", f"loss_context_{len(labels) - 1}"
        if {first, last} <= set(fit.names):
            weights = np.zeros(len(fit.names))
            weights[fit.names.index(first)] = 1.0
            weights[fit.names.index(last)] = -1.0
            rows.append(EffectRow("persistence", outcome, f"in session minus {labels[-1]}",
                                  fit.contrast(weights), fit.observations, fit.clusters))
    return rows


def accuracy_scale(frame: pd.DataFrame) -> dict[str, float]:
    scale = {}
    scored = frame.dropna(subset=["accuracy"])
    for cadence, cell in scored.groupby("time_class"):
        means = cell.groupby("username").agg(accuracy=("accuracy", "mean"), rating=("rating", "mean"),
                                             games=("accuracy", "size"))
        means = means[means["games"] >= 10]
        if len(means) < 10:
            continue
        slope = float(np.polyfit(means["rating"], means["accuracy"], 1)[0])
        scale[cadence] = 1.0 / slope if slope > 0 else float("nan")
    return scale


def describe(frame: pd.DataFrame) -> pd.DataFrame:
    sample = frame[frame["in_session"]].dropna(subset=["expected"])
    rows = []
    for (cadence, result), cell in sample.groupby(["time_class", "previous_result"]):
        rows.append({
            "time_class": cadence,
            "previous_result": result,
            "games": len(cell),
            "players": cell["username"].nunique(),
            "score": round(cell["score"].mean(), 3),
            "expected": round(cell["expected"].mean(), 3),
            "think_seconds": round(cell["think_seconds"].median(), 2),
            "accuracy": round(cell["accuracy"].mean(), 2),
        })
    return pd.DataFrame(rows)


def sample_summary(frame: pd.DataFrame, players: list[dict]) -> dict[str, object]:
    games = sum(player["live_games"] for player in players)
    in_session = frame[frame["in_session"]]
    gaps = in_session["gap_seconds"].dropna()
    return {
        "players": len(players),
        "live_games": games,
        "counted_games": len(frame),
        "counted_games_by_cadence": {
            name: int(count) for name, count in frame["time_class"].value_counts().items()
        },
        "engine_scored_games": int(frame["accuracy"].notna().sum()),
        "sessions": int(frame.groupby("username")["session"].nunique().sum()),
        "share_in_session": round(float(frame["in_session"].mean()), 3),
        "median_gap_seconds": float(gaps.median()) if len(gaps) else float("nan"),
        "median_gap_seconds_by_cadence": {
            name: float(cell["gap_seconds"].median()) for name, cell in in_session.groupby("time_class")
        },
        "share_in_session_by_cadence": {
            name: round(float(cell["in_session"].mean()), 3) for name, cell in frame.groupby("time_class")
        },
        "gap_bin_shares": in_session["gap_bin"].value_counts(normalize=True).round(3).to_dict(),
        "players_by_cadence": {
            name: int(count) for name, count in
            pd.Series([player["main_time_class"] for player in players]).value_counts().items()
        },
    }
