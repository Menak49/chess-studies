from __future__ import annotations

import json
import logging
import random
import statistics
import time
from collections import Counter, defaultdict
from typing import Any

from chesslab.env import get_secret
from chesslab.http import ApiError, NotFoundError
from chesslab.lichess.client import LichessClient
from chesslab.lichess.games import BULK_USERS_LIMIT, fetch_users
from chesslab.settings import LICHESS_TOKEN_ENV, YearMonth
from chesslab.store import KeyedJsonl, VisitedLog
from cheaters import config

logger = logging.getLogger(__name__)

UNFINISHED = {"created", "started", "aborted", "noStart", "unknownFinish"}
MAX_FRONTIER = 20_000
STATUS_INTERVAL_SECONDS = 3.0
RATE_LIMIT_PAUSE = 300


def open_client(min_interval_seconds: float = 0.0) -> LichessClient:
    client = LichessClient(min_interval_seconds=min_interval_seconds)
    token = get_secret(LICHESS_TOKEN_ENV)
    if token:
        client._session.headers["Authorization"] = f"Bearer {token}"
    return client


def fetch_games(client: LichessClient, username: str, months: tuple[YearMonth, ...]) -> list[dict]:
    since = config.epoch(months[0]) * 1000
    until = config.epoch(config.next_month(months[-1])) * 1000
    params = {
        "since": since,
        "until": until,
        "rated": "true",
        "perfType": ",".join(config.CADENCES),
        "moves": "false",
        "pgnInJson": "false",
        "clocks": "false",
        "evals": "false",
        "opening": "false",
    }
    try:
        raw = client.get_ndjson(f"/api/games/user/{username}", params=params)
    except NotFoundError:
        return []
    games = [compact(game, username) for game in raw]
    return sorted((game for game in games if game), key=lambda game: (game["start"], game["end"]))


def compact(raw: dict[str, Any], username: str) -> dict[str, Any] | None:
    players = raw.get("players", {})
    white, black = players.get("white", {}), players.get("black", {})
    white_id = (white.get("user") or {}).get("id")
    black_id = (black.get("user") or {}).get("id")
    if white_id == username:
        colour, me, them, opponent = "white", white, black, black_id
    elif black_id == username:
        colour, me, them, opponent = "black", black, white, white_id
    else:
        return None
    if not opponent or raw.get("status") in UNFINISHED:
        return None
    winner = raw.get("winner")
    result = "draw" if winner is None else ("win" if winner == colour else "loss")
    counted = (
        bool(raw.get("rated"))
        and raw.get("variant") == "standard"
        and raw.get("perf") in config.CADENCES
        and "ratingDiff" in me
        and "rating" in me
        and "rating" in them
    )
    return {
        "game_id": raw["id"],
        "start": int(raw["createdAt"]) // 1000,
        "end": int(raw.get("lastMoveAt", raw["createdAt"])) // 1000,
        "time_class": raw.get("perf"),
        "counted": counted,
        "colour": colour,
        "rating": me.get("rating"),
        "rating_diff": me.get("ratingDiff"),
        "provisional": bool(me.get("provisional")),
        "opponent": opponent,
        "opponent_rating": them.get("rating"),
        "result": result,
    }


def exposure_stratum(games: list[dict[str, Any]]) -> tuple[str, int, int] | None:
    counted = [game for game in games if game["counted"]]
    if len(counted) < config.MIN_EXPOSURE_GAMES:
        return None
    counts = Counter(game["time_class"] for game in counted)
    cadence = max(config.CADENCES, key=lambda name: (counts[name], name == "blitz"))
    rating = int(statistics.median(
        game["rating"] + game["rating_diff"] for game in counted if game["time_class"] == cadence
    ))
    band = config.band_of("lichess", rating)
    if band is None:
        return None
    return cadence, band, rating


class LichessSampler:
    def __init__(self, client: LichessClient, seed: int, max_visits: int) -> None:
        self._client = client
        self._rng = random.Random(seed)
        self._max_visits = max_visits
        self._players = KeyedJsonl(config.players_path("lichess"), lambda row: row["username"])
        self._log = VisitedLog(config.visited_path("lichess"))
        self._kept: Counter[tuple[str, int]] = Counter()
        self._frontier: dict[tuple[str, int], list[str]] = defaultdict(list)
        self._queued: set[str] = set()

    def done(self) -> bool:
        return all(self._kept[stratum] >= config.PLAYERS_PER_STRATUM for stratum in config.strata("lichess"))

    def run(self) -> None:
        for row in self._players.read_all():
            self._kept[(row["cadence"], row["band"])] += 1
            self._queue(row["games"])
        seeds = [json.loads(line)["username"] for line in config.LICHESS_SEEDS.open(encoding="utf-8")]
        self._rng.shuffle(seeds)
        visits = failures = 0
        while not self.done() and visits < self._max_visits:
            username = self._next(seeds)
            if username is None:
                logger.warning("no account left to visit")
                break
            self._log.add(username)
            visits += 1
            try:
                games = fetch_games(self._client, username, (config.EXPOSURE_MONTH,))
            except ApiError as exc:
                failures += 1
                logger.warning("skipping %s: %s", username, exc)
                if failures >= 10:
                    logger.error("the API looks unavailable, stopping")
                    break
                continue
            failures = 0
            self._queue(games)
            stratum = exposure_stratum(games)
            if stratum and self._kept[stratum[:2]] < config.PLAYERS_PER_STRATUM:
                cadence, band, rating = stratum
                self._players.add({"username": username, "cadence": cadence, "band": band,
                                   "rating": rating, "games": games})
                self._kept[(cadence, band)] += 1
            if visits % 25 == 0:
                self._log.save()
                logger.info("%d visits, %d kept, missing %s", visits, sum(self._kept.values()),
                            {f"{c} {b}": config.PLAYERS_PER_STRATUM - self._kept[(c, b)]
                             for c, b in config.strata("lichess")
                             if self._kept[(c, b)] < config.PLAYERS_PER_STRATUM})
        self._log.save()

    def _next(self, seeds: list[str]) -> str | None:
        wanting = sorted(
            (s for s in config.strata("lichess") if self._kept[s] < config.PLAYERS_PER_STRATUM),
            key=lambda s: (self._kept[s], self._rng.random()),
        )
        for stratum in wanting:
            frontier = self._frontier[stratum]
            while frontier:
                index = self._rng.randrange(len(frontier))
                frontier[index], frontier[-1] = frontier[-1], frontier[index]
                username = frontier.pop()
                if username not in self._log:
                    return username
        while seeds:
            username = seeds.pop()
            if username not in self._log:
                return username
        return None

    def _queue(self, games: list[dict[str, Any]]) -> None:
        for game in games:
            if not game["counted"] or game["opponent"] in self._queued:
                continue
            band = config.band_of("lichess", game["opponent_rating"])
            if band is None:
                continue
            frontier = self._frontier[(game["time_class"], band)]
            if len(frontier) < MAX_FRONTIER:
                frontier.append(game["opponent"])
                self._queued.add(game["opponent"])


def collect_follow_up(client: LichessClient) -> int:
    players = KeyedJsonl(config.players_path("lichess"), lambda row: row["username"])
    store = KeyedJsonl(config.games_path("lichess"), lambda row: row["username"])
    months = config.LICHESS_FOLLOW_UP_MONTHS
    for index, row in enumerate(players.read_all(), start=1):
        if row["username"] in store:
            continue
        games = {game["game_id"]: game for game in row["games"]}
        for month in months:
            for game in fetch_games(client, row["username"], (month,)):
                games[game["game_id"]] = game
        row["games"] = sorted(games.values(), key=lambda game: (game["start"], game["end"]))
        store.add(row)
        if index % 10 == 0:
            logger.info("%d players stored", len(store))
    return len(store)


def lookup_statuses(client: LichessClient, usernames: list[str]) -> int:
    store = KeyedJsonl(config.statuses_path("lichess"), lambda row: row["username"])
    pending = [name for name in usernames if name not in store]
    logger.info("%d accounts to look up, %d done already", len(pending), len(usernames) - len(pending))
    for start in range(0, len(pending), BULK_USERS_LIMIT):
        batch = pending[start:start + BULK_USERS_LIMIT]
        try:
            answers = {str(user.get("id")): user for user in fetch_users(client, batch)}
        except ApiError as exc:
            logger.warning("pausing %d s: %s", RATE_LIMIT_PAUSE, exc)
            time.sleep(RATE_LIMIT_PAUSE)
            answers = {str(user.get("id")): user for user in fetch_users(client, batch)}
        now = int(time.time())
        for username in batch:
            user = answers.get(username)
            store.add({
                "username": username,
                "found": user is not None,
                "tos_violation": bool(user and user.get("tosViolation")),
                "disabled": bool(user and user.get("disabled")),
                "created_at": user.get("createdAt") if user else None,
                "seen_at": user.get("seenAt") if user else None,
                "fetched_at": now,
            })
        logger.info("%d/%d looked up", min(start + BULK_USERS_LIMIT, len(pending)), len(pending))
    return len(store)
