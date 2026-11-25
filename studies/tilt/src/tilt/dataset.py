"""The analysis frame: one row per counted game of a sampled player.

Each row carries the game's own measures (result against the expectation of
both ratings before it, time spent per move, and accuracy and blunders where
the engine scored it) and its context from the timeline (previous result, gap,
rank in the session, losing streak, last game across a break). The previous
game's accuracy is joined too when the engine scored it.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from tilt import config
from tilt.timeline import TimelineGame, link, window_bounds

RESULT_SCORE = {"win": 1.0, "draw": 0.5, "loss": 0.0}


def expected_score(rating: float, opponent_rating: float) -> float:
    """The Elo expectation the rating gap gives, as the sites' own systems imply it."""
    return 1.0 / (1.0 + 10.0 ** ((opponent_rating - rating) / 400.0))


def gap_bin(gap: float | None) -> str | None:
    if gap is None or np.isnan(gap):
        return None
    for bound, label in config.GAP_BINS:
        if gap < bound:
            return label
    return None


def read_evaluations(path: Path) -> dict[tuple[str, str], dict[str, float]]:
    """Engine scores per (game, player), from the shared evaluation CSV."""
    if not path.exists():
        return {}
    scores: dict[tuple[str, str], dict[str, float]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if not row.get("accuracy"):
                continue
            moves = int(row["moves_scored"])
            scores[(row["game_id"], row["username"])] = {
                "accuracy": float(row["accuracy"]),
                "acpl": float(row["acpl"]) if row.get("acpl") else np.nan,
                "blunders": int(row["blunders"]),
                "mistakes": int(row["mistakes"]),
                "moves_scored": moves,
            }
    return scores


def build_frame(timelines: Iterable[dict], evaluations: dict[tuple[str, str], dict]) -> pd.DataFrame:
    window_start, window_end = window_bounds()
    rows: list[dict] = []
    for player in timelines:
        username = player["username"]
        games = [TimelineGame.from_dict(game) for game in player["games"]]
        linked = link(games, window_start, window_end)
        for index, item in enumerate(linked):
            game = item.game
            follower = linked[index + 1] if index + 1 < len(linked) else None
            if not game.counted:
                continue
            scores = evaluations.get((game.game_id, username), {})
            if scores.get("moves_scored", 0) < config.MIN_MOVES_SCORED:
                scores = {}
            previous = (
                evaluations.get((item.previous_game_id, username), {})
                if item.previous_game_id else {}
            )
            if previous.get("moves_scored", 0) < config.MIN_MOVES_SCORED:
                previous = {}
            rows.append({
                "username": username,
                "player_cadence": player["main_time_class"],
                "player_band": player["band"],
                "player_rating": player["rating"],
                "game_id": game.game_id,
                "start": game.start,
                "time_class": game.time_class,
                "time_control": game.time_control,
                "colour": game.colour,
                "rating": item.pre_rating,
                "opponent_rating": item.opponent_pre_rating,
                "rating_after": game.rating,
                "result": game.result,
                "result_code": game.result_code,
                "score": RESULT_SCORE[game.result],
                "expected": (
                    expected_score(item.pre_rating, item.opponent_pre_rating)
                    if item.pre_rating is not None else np.nan
                ),
                "think_seconds": game.think_seconds,
                "gap_seconds": item.gap_seconds,
                "session": item.session,
                "session_rank": item.session_rank,
                "previous_result": item.previous_result,
                "previous_result_code": item.previous_result_code,
                "loss_streak": item.loss_streak,
                "continued": item.continued,
                "next_gap_seconds": follower.gap_seconds if item.continued else np.nan,
                "last_result": item.last_result,
                "last_same_pool": item.last_same_pool,
                # The same opponent as the game just before: a rematch.
                "rematch": index > 0 and linked[index - 1].game.opponent == game.opponent,
                "accuracy": scores.get("accuracy", np.nan),
                "acpl": scores.get("acpl", np.nan),
                "blunders": scores.get("blunders", np.nan),
                "moves_scored": scores.get("moves_scored", np.nan),
                "previous_accuracy": previous.get("accuracy", np.nan),
            })
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    return add_derived(frame)


def add_derived(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["fe_group"] = frame["username"] + "|" + frame["time_control"]
    frame["surplus"] = frame["score"] - frame["expected"]
    frame["blunder_rate"] = 100.0 * frame["blunders"] / frame["moves_scored"]
    frame["log_think"] = np.log(frame["think_seconds"].where(frame["think_seconds"] > 0))
    frame["rating_gap"] = (frame["opponent_rating"] - frame["rating"]) / 100.0
    pool = [frame["username"], frame["time_class"]]
    frame["rating_drift"] = (frame["rating"] - frame.groupby(pool)["rating"].transform("mean")) / 100.0
    frame["white"] = (frame["colour"] == "white").astype(float)
    frame["gap_bin"] = frame["gap_seconds"].map(gap_bin)
    frame["break_bin"] = frame["gap_seconds"].map(
        lambda gap: None if gap is None or np.isnan(gap) else config.break_bin(gap)
    )
    frame["in_session"] = frame["previous_result"].notna()
    frame["report_group"] = frame["player_rating"].map(config.report_group)
    for result in ("loss", "draw"):
        frame[f"after_{result}"] = (frame["previous_result"] == result).astype(float)
    # Each player weighs the same in the models that use every game, whatever
    # their volume; the engine's runs are capped already, so left unweighted.
    frame["player_weight"] = 1.0 / frame.groupby("username")["game_id"].transform("size")
    return frame
