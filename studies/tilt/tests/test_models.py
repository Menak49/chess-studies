import numpy as np
import pandas as pd

from tilt import analysis
from tilt.dataset import add_derived, expected_score, gap_bin
from tilt.statistics import within_fit


def test_within_fit_recovers_a_slope_despite_group_effects():
    rng = np.random.default_rng(0)
    groups = np.repeat(np.arange(200), 20)
    level = rng.normal(0, 10, 200)[groups]
    x = rng.normal(0, 1, groups.size) + level / 5  # correlated with the group effect
    y = level + 2.0 * x + rng.normal(0, 1, groups.size)
    frame = pd.DataFrame({"y": y, "x": x, "fe_group": groups, "username": groups})
    fit = within_fit(frame, "y", ["x"])
    estimate = fit.estimate("x")
    assert abs(estimate.value - 2.0) < 0.05
    assert estimate.ci_low < 2.0 < estimate.ci_high


def test_gap_bins_and_expected_score():
    assert gap_bin(5) == "<10 s" and gap_bin(45) == "30 s-2 min" and gap_bin(None) is None
    assert gap_bin(60 * 60) is None
    assert expected_score(1500, 1500) == 0.5
    assert round(expected_score(1600, 1400), 3) == 0.76


def synthetic_frame(effect: float, seed: int = 1) -> pd.DataFrame:
    """Sessions of games where accuracy drops by `effect` after a loss."""
    rng = np.random.default_rng(seed)
    extra = np.random.default_rng(seed + 100)  # draws added later, kept apart
    rows = []
    for player in range(120):
        skill = rng.normal(75, 6)
        previous, streak = None, 0
        for index in range(50):
            session_rank = index % 10 + 1
            accuracy = skill - 0.1 * session_rank + rng.normal(0, 6)
            if previous == "loss" and session_rank > 1:
                accuracy -= effect
            result = rng.choice(["win", "loss", "draw"], p=[0.47, 0.47, 0.06])
            in_session = session_rank > 1
            streak = streak + 1 if in_session and previous == "loss" else 0
            gap = float(rng.integers(1, 1500)) if in_session else float(extra.integers(1800, 90000))
            rows.append({
                "username": f"p{player}", "player_cadence": "blitz", "player_band": 1200,
                "player_rating": 1300,
                "game_id": f"{player}-{index}", "start": index, "time_class": "blitz",
                "time_control": "180", "colour": "white" if index % 2 else "black",
                "rating": 1300, "opponent_rating": 1300 + rng.integers(-50, 50),
                "result": result, "result_code": result, "score": {"win": 1, "draw": .5, "loss": 0}[result],
                "expected": 0.5, "think_seconds": 3.0 + extra.normal(0, 0.3), "gap_seconds": gap if index else np.nan,
                "session": index // 10, "session_rank": session_rank,
                "previous_result": previous if in_session else None, "previous_result_code": None,
                "loss_streak": streak, "continued": session_rank < 10, "next_gap_seconds": 5.0,
                "rematch": bool(index % 3 == 0), "last_result": previous, "last_same_pool": True if previous else None,
                "accuracy": accuracy, "acpl": 50.0, "blunders": 1, "moves_scored": 30,
                "previous_accuracy": np.nan,
            })
            previous = result
    return add_derived(pd.DataFrame(rows))


def test_main_effect_finds_an_injected_drop_and_none_when_absent():
    with_tilt = {row.term: row for row in analysis.main_effects(synthetic_frame(2.0))
                 if row.outcome == "accuracy"}
    assert with_tilt["loss"].estimate.ci_low < -2.0 < with_tilt["loss"].estimate.ci_high
    without = {row.term: row for row in analysis.main_effects(synthetic_frame(0.0))
               if row.outcome == "accuracy"}
    assert without["loss"].estimate.ci_low < 0 < without["loss"].estimate.ci_high


def test_every_model_runs_on_a_synthetic_frame():
    frame = synthetic_frame(1.0)
    for model in (analysis.by_gap, analysis.gap_contrast, analysis.persistence, analysis.by_opponent, analysis.by_streak, analysis.by_group, analysis.by_cadence,
                  analysis.behaviour):
        assert model(frame)


def test_rating_drift_is_measured_against_each_six_month_period():
    from datetime import datetime, timezone

    from tilt.dataset import drift_period

    def at(year, month):
        return datetime(year, month, 15, tzinfo=timezone.utc).timestamp()

    starts = pd.Series([at(2026, 10), at(2026, 5), at(2026, 4), at(2025, 11), at(2025, 10), at(2024, 11), None])
    assert drift_period(starts).tolist()[:6] == [0, 0, 1, 1, 2, 3]
    assert np.isnan(drift_period(starts).iloc[6])
