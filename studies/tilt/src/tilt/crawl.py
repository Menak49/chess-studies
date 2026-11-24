"""chess.com: sampling players and reading every game of their window.

The walk starts from club rosters and then follows the opponent graph, as
elo-drift does, but what it keeps is different: a visited player is either
kept whole (every live game of `config.WINDOW`) or not at all. A player is kept
when they have enough scorable games and the band of their main cadence still
wants players.

Opponents met in a game join the frontier of the band their rating in that
game falls in, and the walk always draws from the band that is furthest from
its quota. That is what fills the thin bands at both ends of the rating range
instead of the crowded middle alone.

Meeting players through games favours the ones who play a lot. For this study
that is close to the population of interest, players who play sessions, but it
is a selection, and the report says so.
"""

from __future__ import annotations

import logging
import random
import statistics
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from chesslab.chesscom import ChessComClient, fetch_monthly_archive
from chesslab.http import ApiError
from chesslab.records import GameRecord, classify_result, count_plies
from chesslab.settings import YearMonth
from chesslab.store import GameStore, KeyedJsonl, VisitedLog
from tilt import config
from tilt.timeline import TimelineGame, build_timeline

logger = logging.getLogger(__name__)

#: Candidates kept per band; beyond this, new opponents are dropped.
MAX_FRONTIER_PER_BAND = 50_000


class ArchiveSource(Protocol):
    def games(self, username: str, month: YearMonth) -> list[dict[str, Any]]: ...


class ChessComArchives:
    def __init__(self, client: ChessComClient) -> None:
        self._client = client

    def games(self, username: str, month: YearMonth) -> list[dict[str, Any]]:
        return fetch_monthly_archive(self._client, username, month)


def open_timelines() -> KeyedJsonl:
    return KeyedJsonl(config.timelines_path(), lambda row: row["username"])


@dataclass
class CrawlStats:
    archives_read: int = 0
    players_visited: int = 0
    players_kept: int = 0
    too_few_games: int = 0
    outside_window: int = 0
    band_full: int = 0
    games_stored: int = 0
    failures: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def main_cadence(games: list[TimelineGame]) -> str:
    """The scorable cadence a player played most, blitz on a tie."""
    counts = Counter(game.time_class for game in games if game.scorable)
    return max(config.OUTCOME_TIME_CLASSES, key=lambda name: (counts[name], name == "blitz"))


def player_rating(games: list[TimelineGame], cadence: str) -> int | None:
    """Median rating over the player's scorable games of one cadence."""
    ratings = [game.rating for game in games if game.scorable and game.time_class == cadence]
    ratings = [rating for rating in ratings if rating]
    return int(statistics.median(ratings)) if ratings else None


def scored_run(games: list[TimelineGame], rng: random.Random) -> list[TimelineGame]:
    """The scorable games sent to the engine: all of them, or one contiguous run.

    A run rather than a random subset keeps each game next to the one before
    it, so that the previous game's own accuracy is known too.
    """
    scorable = [game for game in games if game.scorable]
    size = config.MAX_SCORED_GAMES_PER_PLAYER
    if len(scorable) <= size:
        return scorable
    start = rng.randrange(len(scorable) - size + 1)
    return scorable[start:start + size]


def game_record(raw: dict[str, Any], month: YearMonth) -> GameRecord:
    white, black = raw["white"], raw["black"]
    accuracies = raw.get("accuracies") or {}
    return GameRecord(
        game_id=raw.get("uuid") or raw["url"],
        url=raw["url"],
        platform="chesscom",
        year=month.year,
        month=str(month),
        time_class=raw["time_class"],
        time_control=str(raw.get("time_control", "")),
        ply_count=count_plies(raw["pgn"]),
        white_username=str(white["username"]).lower(),
        white_rating=int(white["rating"]),
        white_result=classify_result(str(white.get("result", ""))),
        black_username=str(black["username"]).lower(),
        black_rating=int(black["rating"]),
        black_result=classify_result(str(black.get("result", ""))),
        pgn=raw["pgn"],
        reported_accuracy_white=accuracies.get("white"),
        reported_accuracy_black=accuracies.get("black"),
    )


class PlayerSampler:
    """Fills each rating band with players read in full over the window."""

    def __init__(
        self,
        source: ArchiveSource,
        timelines: KeyedJsonl,
        games: GameStore,
        log: VisitedLog,
        *,
        rng: random.Random | None = None,
        per_band: int = config.PLAYERS_PER_BAND,
        max_requests: int = 20_000,
        stall_requests: int = 3_000,
        max_consecutive_failures: int = 10,
    ) -> None:
        self._source = source
        self._timelines = timelines
        self._games = games
        self._log = log
        self._rng = rng or random.Random(0)
        self._per_band = per_band
        self._max_requests = max_requests
        self._stall_requests = stall_requests
        self._max_failures = max_consecutive_failures
        self._kept: Counter[int] = Counter()
        self._frontier: dict[int, list[str]] = defaultdict(list)
        self._queued: set[str] = set()
        self._last_progress_at = 0
        self.stats = CrawlStats()

    # -- public API ---------------------------------------------------------

    @property
    def is_complete(self) -> bool:
        return all(self._kept[band] >= self._per_band for band in config.bands())

    @property
    def progress(self) -> dict[str, int]:
        return {str(band): self._kept[band] for band in config.bands()}

    def crawl(self, seeds: list[str]) -> CrawlStats:
        self._resume()
        seed_queue = deque(seeds)
        failures = 0
        while not self.is_complete and self.stats.archives_read < self._max_requests:
            if self.stats.archives_read - self._last_progress_at >= self._stall_requests:
                logger.warning("no player kept in %d requests, stopping", self._stall_requests)
                break
            username = self._next(seed_queue)
            if username is None:
                logger.warning("no account left to visit")
                break
            try:
                self.visit(username)
            except ApiError as exc:
                failures += 1
                self.stats.failures += 1
                logger.warning("skipping %s: %s", username, exc)
                if failures >= self._max_failures:
                    logger.error("the API looks unavailable, stopping")
                    break
            else:
                failures = 0
            if self.stats.players_visited % 50 == 0:
                self._log.save()
                logger.info(
                    "%d requests, %d visited, %d kept, bands %s",
                    self.stats.archives_read, self.stats.players_visited,
                    self.stats.players_kept, self.progress,
                )
        self._log.save()
        return self.stats

    def visit(self, username: str) -> bool:
        """Read a player's window; keep them if they qualify. Returns whether kept."""
        self._log.add(username)
        self.stats.players_visited += 1
        raw_by_id: dict[str, tuple[dict[str, Any], YearMonth]] = {}
        for month in config.WINDOW:
            for raw in self._source.games(username, month):
                raw_by_id[raw.get("uuid") or raw.get("url", "")] = (raw, month)
            self.stats.archives_read += 1

        timeline = build_timeline((raw for raw, _ in raw_by_id.values()), username)
        self._queue_opponents(timeline)

        if sum(game.scorable for game in timeline) < config.MIN_SCORABLE_GAMES:
            self.stats.too_few_games += 1
            return False
        cadence = main_cadence(timeline)
        rating = player_rating(timeline, cadence)
        band = config.band_of(rating) if rating is not None else None
        if band is None:
            self.stats.outside_window += 1
            return False
        if self._kept[band] >= self._per_band:
            self.stats.band_full += 1
            return False

        run = scored_run(timeline, self._rng)
        self._timelines.add({
            "username": username,
            "main_time_class": cadence,
            "rating": rating,
            "band": band,
            "scored_game_ids": [game.game_id for game in run],
            "games": [game.to_dict() for game in timeline],
        })
        for game in run:
            raw, month = raw_by_id[game.game_id]
            if self._games.add(game_record(raw, month)):
                self.stats.games_stored += 1
        self._kept[band] += 1
        self.stats.players_kept += 1
        self._last_progress_at = self.stats.archives_read
        return True

    # -- internals ----------------------------------------------------------

    def _resume(self) -> None:
        for row in self._timelines.read_all():
            self._kept[row["band"]] += 1
            self._queue_opponents([TimelineGame.from_dict(game) for game in row["games"]])

    def _next(self, seed_queue: deque[str]) -> str | None:
        """A candidate from the band furthest from its quota, else a seed."""
        wanting = sorted(
            (band for band in config.bands() if self._kept[band] < self._per_band),
            key=lambda band: (self._kept[band], self._rng.random()),
        )
        for band in wanting:
            frontier = self._frontier[band]
            while frontier:
                username = self._pop_random(frontier)
                if username not in self._log:
                    return username
        while seed_queue:
            username = seed_queue.popleft()
            if username not in self._log:
                return username
        return None

    def _pop_random(self, frontier: list[str]) -> str:
        index = self._rng.randrange(len(frontier))
        frontier[index], frontier[-1] = frontier[-1], frontier[index]
        return frontier.pop()

    def _queue_opponents(self, timeline: list[TimelineGame]) -> None:
        for game in timeline:
            if game.time_class not in config.OUTCOME_TIME_CLASSES or not game.opponent_rating:
                continue
            band = config.band_of(game.opponent_rating)
            if band is None or game.opponent in self._queued:
                continue
            if len(self._frontier[band]) >= MAX_FRONTIER_PER_BAND:
                continue
            self._queued.add(game.opponent)
            self._frontier[band].append(game.opponent)
