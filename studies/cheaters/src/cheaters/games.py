from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Any

from cheaters import config

SCORE = {"win": 1.0, "draw": 0.5, "loss": 0.0}
STALE_SECONDS = 300


@dataclass
class PoolGame:
    game_id: str
    start: int
    end: int
    pool: str
    result: str
    opponent: str
    before: float | None
    after: float
    opponent_before: float | None
    provisional: bool
    adjustment: float | None = None

    @property
    def change(self) -> float | None:
        return None if self.before is None else self.after - self.before

    @property
    def expected(self) -> float | None:
        if self.before is None or self.opponent_before is None:
            return None
        return expected_score(self.before, self.opponent_before)


def expected_score(rating: float, opponent: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((opponent - rating) / 400.0))


def pool_games(site: str, games: list[dict[str, Any]]) -> dict[str, list[PoolGame]]:
    pools: dict[str, list[PoolGame]] = {}
    for game in sorted(games, key=lambda game: (game["start"] or game["end"], game["end"])):
        if not game["counted"] or game["time_class"] not in config.CADENCES:
            continue
        if site == "chesscom" and game.get("rules", "chess") != "chess":
            continue
        pools.setdefault(game["time_class"], []).append(game)
    builder = lichess_pool if site == "lichess" else chesscom_pool
    return {pool: drop_if_noisy(site, builder(pool, rows)) for pool, rows in pools.items()}


def drop_if_noisy(site: str, games: list[PoolGame]) -> list[PoolGame]:
    threshold = config.ADJUSTMENT_THRESHOLD[site]
    negative = sum(game.adjustment is not None and game.adjustment <= -threshold for game in games)
    if games and negative > config.MAX_NEGATIVE_JUMP_SHARE * len(games):
        for game in games:
            game.adjustment = None
    return games


def lichess_pool(pool: str, rows: list[dict[str, Any]]) -> list[PoolGame]:
    games = [
        PoolGame(
            game_id=row["game_id"],
            start=row["start"],
            end=row["end"],
            pool=pool,
            result=row["result"],
            opponent=row["opponent"],
            before=row["rating"],
            after=row["rating"] + row["rating_diff"],
            opponent_before=row["opponent_rating"],
            provisional=row["provisional"],
        )
        for row in rows
    ]
    rating = None
    for previous, game in zip([None] + games, games):
        diff = game.after - game.before
        if previous is None:
            rating = game.after
            continue
        stale = game.before == previous.before and game.start - previous.end <= STALE_SECONDS
        game.adjustment = 0 if stale else game.before - rating
        rating = (rating if stale else game.before) + diff
    return games


def chesscom_pool(pool: str, rows: list[dict[str, Any]]) -> list[PoolGame]:
    games: list[PoolGame] = []
    previous_after: float | None = None
    for row in rows:
        before = previous_after
        opponent_before = None
        if before is not None:
            opponent_before = row["opponent_rating"] + (row["rating"] - before)
        games.append(PoolGame(
            game_id=row["game_id"],
            start=row["start"] or row["end"],
            end=row["end"],
            pool=pool,
            result=row["result"],
            opponent=row["opponent"],
            before=before,
            after=row["rating"],
            opponent_before=opponent_before,
            provisional=False,
        ))
        previous_after = row["rating"]
    scales = local_scales(games)
    for game, scale in zip(games, scales):
        if game.expected is not None and scale is not None:
            game.adjustment = game.change - scale * (SCORE[game.result] - game.expected)
    return games


def local_scales(games: list[PoolGame], neighbours: int = 15) -> list[float | None]:
    points: list[tuple[int, float]] = []
    for index, game in enumerate(games):
        if game.expected is None:
            continue
        surprise = SCORE[game.result] - game.expected
        if abs(surprise) > 0.3:
            points.append((index, game.change / surprise))
    if len(points) < 10:
        return [None] * len(games)
    scales: list[float | None] = []
    cursor = 0
    for index in range(len(games)):
        while cursor + 1 < len(points) and points[cursor + 1][0] <= index:
            cursor += 1
        low = max(0, cursor - neighbours)
        high = min(len(points), low + 2 * neighbours + 1)
        low = max(0, high - 2 * neighbours - 1)
        scales.append(statistics.median(ratio for _, ratio in points[low:high]))
    return scales
