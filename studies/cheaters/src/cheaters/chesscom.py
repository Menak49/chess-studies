from __future__ import annotations

import json
import logging
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterator

from chesslab.chesscom import ChessComClient, NotFoundError, fetch_monthly_archive
from chesslab.http import ApiError
from chesslab.store import KeyedJsonl
from cheaters import config
from tilt.timeline import build_timeline

logger = logging.getLogger(__name__)

TILT_MONTHS = ("2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10")


def read_rows(path: Path, wanted: set[str] | None = None) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if wanted is not None and line[14:14 + 60].split('"', 1)[0] not in wanted:
                continue
            yield json.loads(line)


def exposure_stratum(games: list[dict[str, Any]]) -> tuple[str, int, int] | None:
    start, end = config.month_bounds(config.EXPOSURE_MONTH)
    counted = [game for game in games if game["counted"] and start <= game["end"] < end]
    if len(counted) < config.MIN_EXPOSURE_GAMES:
        return None
    counts = Counter(game["time_class"] for game in counted)
    cadence = max(config.CADENCES, key=lambda name: (counts[name], name == "blitz"))
    rating = int(statistics.median(game["rating"] for game in counted if game["time_class"] == cadence))
    band = config.band_of("chesscom", rating)
    if band is None:
        return None
    return cadence, band, rating


def select_players(seed: int) -> list[dict[str, Any]]:
    candidates: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in read_rows(config.TILT_HISTORY):
        stratum = exposure_stratum(row["games"])
        if stratum is None:
            continue
        cadence, band, rating = stratum
        candidates[(cadence, band)].append(
            {"username": row["username"], "cadence": cadence, "band": band, "rating": rating}
        )
    rng = random.Random(seed)
    chosen = []
    for stratum in config.strata("chesscom"):
        pool = sorted(candidates.get(stratum, []), key=lambda row: row["username"])
        rng.shuffle(pool)
        chosen += pool[: config.PLAYERS_PER_STRATUM]
        logger.info("%s %d: %d candidates, %d kept", *stratum, len(pool),
                    min(len(pool), config.PLAYERS_PER_STRATUM))
    first, last = config.follow_up_bounds()
    wanted = {row["username"] for row in chosen}
    games: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in (config.TILT_HISTORY, config.TILT_TIMELINES):
        for row in read_rows(path, wanted):
            games[row["username"]] += [g for g in row["games"] if first <= g["end"] < last]
    for row in chosen:
        row["games"] = games[row["username"]]
    return chosen


def collect_players(client: ChessComClient, seed: int) -> int:
    store = KeyedJsonl(config.games_path("chesscom"), lambda row: row["username"])
    if len(store):
        logger.info("%d players already stored", len(store))
    new_months = [month for month in config.FOLLOW_UP_MONTHS if str(month) not in TILT_MONTHS]
    for index, row in enumerate(select_players(seed), start=1):
        if row["username"] in store:
            continue
        raw_games: list[dict[str, Any]] = []
        for month in new_months:
            raw_games += fetch_monthly_archive(client, row["username"], month)
        extra = [game.to_dict() for game in build_timeline(raw_games, row["username"])]
        games = {game["game_id"]: game for game in row["games"] + extra}
        row["games"] = sorted(games.values(), key=lambda game: (game["start"] or game["end"], game["end"]))
        store.add(row)
        if index % 25 == 0:
            logger.info("%d players stored", len(store))
    return len(store)


def exposure_opponents(path: Path | None = None) -> list[str]:
    start, end = config.month_bounds(config.EXPOSURE_MONTH)
    names: set[str] = set()
    for row in KeyedJsonl(path or config.games_path("chesscom"), lambda row: row["username"]).read_all():
        for game in row["games"]:
            if game["counted"] and start <= game["end"] < end:
                names.add(game["opponent"])
    return sorted(names)


def lookup_statuses(client: ChessComClient, usernames: list[str]) -> int:
    store = KeyedJsonl(config.statuses_path("chesscom"), lambda row: row["username"])
    pending = [name for name in usernames if name not in store]
    logger.info("%d accounts to look up, %d done already", len(pending), len(usernames) - len(pending))
    failures = 0
    for index, username in enumerate(pending, start=1):
        try:
            payload = client.get(f"player/{username}")
            row = {
                "username": username,
                "status": payload.get("status"),
                "joined": payload.get("joined"),
                "last_online": payload.get("last_online"),
            }
        except NotFoundError:
            row = {"username": username, "status": "not_found", "joined": None, "last_online": None}
        except ApiError as exc:
            failures += 1
            logger.warning("skipping %s: %s", username, exc)
            if failures >= 10:
                logger.error("the API looks unavailable, stopping")
                break
            continue
        failures = 0
        row["fetched_at"] = int(time.time())
        store.add(row)
        if index % 2000 == 0:
            logger.info("%d/%d looked up", index, len(pending))
    return len(store)
