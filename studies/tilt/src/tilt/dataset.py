"""The analysis frame: one row per counted game of a sampled player.

Each row carries the game's own measures (result against the expectation of
both ratings before it, time spent per move, and accuracy and blunders where
the engine scored it) and its context from the timeline (previous result, gap,
rank in the session, losing streak, last game across a break). The previous
game's accuracy is joined too when the engine scored it.
"""

from __future__ import annotations

import csv
import sys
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


def _shared(value):
    """One copy of each short string: millions of rows repeat a handful of them."""
    return sys.intern(value) if isinstance(value, str) else value


def build_frame(timelines: Iterable[dict], evaluations: dict[tuple[str, str], dict]) -> pd.DataFrame:
    """One row per counted game. `timelines` is read once, so it may be a stream.

    Rows are kept as tuples rather than dicts, their repeated strings shared,
    and turned into a frame every `CHUNK_PLAYERS` players: two years of a
    thousand players are several million rows, too many to hold as tuples.
    """
    window_start, window_end = window_bounds()
    rows: list[tuple] = []
    chunks: list[pd.DataFrame] = []
    for number, player in enumerate(timelines, start=1):
        if number % CHUNK_PLAYERS == 0 and rows:
            chunks.append(pd.DataFrame.from_records(rows, columns=COLUMNS))
            rows = []
        username = _shared(player["username"])
        cadence = _shared(player["main_time_class"])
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
            rows.append((
                username,
                cadence,
                player["band"],
                player["rating"],
                game.game_id,
                game.start,
                _shared(game.time_class),
                _shared(game.time_control),
                _shared(game.colour),
                item.pre_rating,
                item.opponent_pre_rating,
                game.rating,
                _shared(game.result),
                _shared(game.result_code),
                RESULT_SCORE[game.result],
                (
                    expected_score(item.pre_rating, item.opponent_pre_rating)
                    if item.pre_rating is not None else np.nan
                ),
                game.think_seconds,
                item.gap_seconds,
                item.session,
                item.session_rank,
                _shared(item.previous_result),
                _shared(item.previous_result_code),
                item.loss_streak,
                item.continued,
                follower.gap_seconds if item.continued else np.nan,
                _shared(item.last_result),
                item.last_same_pool,
                # The same opponent as the game just before: a rematch.
                index > 0 and linked[index - 1].game.opponent == game.opponent,
                scores.get("accuracy", np.nan),
                scores.get("acpl", np.nan),
                scores.get("blunders", np.nan),
                scores.get("moves_scored", np.nan),
                previous.get("accuracy", np.nan),
            ))
    if rows:
        chunks.append(pd.DataFrame.from_records(rows, columns=COLUMNS))
    del rows
    if not chunks:
        return pd.DataFrame()
    frame = pd.concat(chunks, ignore_index=True)
    del chunks
    if frame.empty:
        return pd.DataFrame()
    return add_derived(frame)


#: Players whose rows are turned into a frame at once by `build_frame`.
CHUNK_PLAYERS = 50

#: The columns of `build_frame`, in the order of its rows.
COLUMNS = [
    "username", "player_cadence", "player_band", "player_rating", "game_id", "start",
    "time_class", "time_control", "colour", "rating", "opponent_rating", "rating_after",
    "result", "result_code", "score", "expected", "think_seconds", "gap_seconds", "session",
    "session_rank", "previous_result", "previous_result_code", "loss_streak", "continued",
    "next_gap_seconds", "last_result", "last_same_pool", "rematch", "accuracy", "acpl",
    "blunders", "moves_scored", "previous_accuracy",
]


def drift_period(start: pd.Series) -> pd.Series:
    """Each game's period for the rating drift: 0 for the window's last
    `config.DRIFT_PERIOD_MONTHS` months, 1 for those before, and so on."""
    last = config.WINDOW[-1]
    moment = pd.to_datetime(start, unit="s", utc=True)
    months_back = (last.year - moment.dt.year) * 12 + (last.month - moment.dt.month)
    return (months_back.clip(lower=0) // config.DRIFT_PERIOD_MONTHS).astype("float32")


def add_derived(frame: pd.DataFrame) -> pd.DataFrame:
    """The derived columns, added in place: the frame is too large to copy."""
    frame["fe_group"] = frame["username"] + "|" + frame["time_control"]
    frame["surplus"] = frame["score"] - frame["expected"]
    frame["blunder_rate"] = 100.0 * frame["blunders"] / frame["moves_scored"]
    frame["log_think"] = np.log(frame["think_seconds"].where(frame["think_seconds"] > 0))
    frame["rating_gap"] = (frame["opponent_rating"] - frame["rating"]) / 100.0
    pool = [frame["username"], frame["time_class"], drift_period(frame["start"])]
    pool_mean = frame.groupby(pool, dropna=False)["rating"].transform("mean")
    frame["rating_drift"] = (frame["rating"] - pool_mean) / 100.0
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
