"""One named player, read like a sampled one and measured by the same models.

A player chosen by hand is not part of the sample: adding them would bend the
strata. They are stored apart and compared with the sample instead. With one
player, errors cannot be clustered by player, so they are clustered by session.
Results go under `data/tilt/` and are not tracked.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from tilt import config
from tilt.analysis import behaviour, by_cadence, by_streak, gap_contrast, main_effects
from tilt.crawl import ArchiveSource, main_cadence, open_timelines, player_rating
from tilt.dataset import build_frame, read_evaluations
from tilt.timeline import build_timeline

logger = logging.getLogger(__name__)


def read_player(source: ArchiveSource, username: str) -> dict:
    """The player's window as a timeline row, whatever their rating or volume."""
    username = username.lower()
    raw_games: list[dict] = []
    for month in config.WINDOW:
        raw_games += source.games(username, month)
    timeline = build_timeline(raw_games, username)
    cadence = main_cadence(timeline)
    rating = player_rating(timeline, cadence)
    return {
        "username": username,
        "main_time_class": cadence,
        "rating": rating,
        "band": config.band_of(rating) if rating is not None else None,
        "games": [game.to_dict() for game in timeline],
    }


def session_clusters(frame: pd.DataFrame) -> pd.DataFrame:
    """The frame with each session standing in for a player as the cluster.

    The models cluster on `username`; for a single player that is one cluster.
    The fixed effects (`fe_group`) and weights are computed before, so only
    the clustering changes.
    """
    frame = frame.copy()
    frame["username"] = frame["username"] + "#" + frame["session"].astype(str)
    return frame


def personal_effects(row: dict) -> pd.DataFrame:
    frame = build_frame([row], read_evaluations(config.evaluations_path()))
    if frame.empty:
        return pd.DataFrame()
    frame = session_clusters(frame)
    rows = []
    for model in (main_effects, gap_contrast, by_streak, by_cadence, behaviour):
        try:
            rows += [effect.as_dict() for effect in model(frame)]
        except (ValueError, KeyError, np.linalg.LinAlgError) as exc:  # too few games for a model
            logger.warning("%s: %s", model.__name__, exc)
    return pd.DataFrame(rows)


def personal_profile(effects: pd.DataFrame) -> pd.DataFrame:
    """The player's own loss effects placed in the sample's spread of players.

    Needs the sample's `profiles_spread.csv`, written by `report`.
    """
    from tilt.profiles import PROFILE_OUTCOMES, place

    path = config.TABLES / "profiles_spread.csv"
    if effects.empty or not path.exists():
        return pd.DataFrame()
    spread = pd.read_csv(path).set_index("outcome")
    rows = []
    for outcome in PROFILE_OUTCOMES:
        own = effects[(effects["model"] == "main") & (effects["outcome"] == outcome)
                      & (effects["term"] == "loss")]
        if own.empty or outcome not in spread.index:
            continue
        placed = place(float(own["estimate"].iloc[0]), float(own["std_error"].iloc[0]),
                       spread.loc[outcome])
        rows.append({"outcome": outcome, "games": int(own["games"].iloc[0]),
                     **{name: round(value, 4) for name, value in placed.items()}})
    return pd.DataFrame(rows)


def personal_dir() -> Path:
    return config.DATA / "processed" / "personal"


def open_personal():
    """Named players read over the current window; a new window starts a new file."""
    return open_timelines(config.DATA / "raw" / f"personal_from_{config.WINDOW[0]}.jsonl")
