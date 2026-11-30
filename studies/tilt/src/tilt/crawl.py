"""chess.com: sampling players and reading every game of their window.

The walk starts from club rosters and then follows the opponent graph, as
elo-drift does, but what it keeps is different: a visited player is either
kept whole (every live game of `config.SAMPLING_WINDOW`) or not at all. A
player is kept when they have enough counted games and the stratum of their
main cadence and rating still wants players. Their earlier months are read
afterwards, by `read_history`.

Opponents met in a game join the frontier of the stratum of that game's
cadence and their rating in it, and the walk always draws from the stratum
that is furthest from its quota. That is what fills bullet and the thin bands
at both ends of the rating range instead of the crowded middle of rapid alone.

Meeting players through games favours the ones who play a lot. For this study
that is close to the population of interest, players who play sessions, but it
is a selection, and the report says so.
"""

from __future__ import annotations

import json
import logging
import random
import re
import statistics
from collections import Counter, defaultdict, deque
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterator, Protocol

from chesslab.chesscom import ChessComClient, fetch_monthly_archive
from chesslab.http import ApiError
from chesslab.settings import YearMonth
from chesslab.store import KeyedJsonl, VisitedLog
from tilt import config
from tilt.timeline import TimelineGame, build_timeline

logger = logging.getLogger(__name__)

#: Candidates kept per stratum; beyond this, new opponents are dropped.
MAX_FRONTIER_PER_STRATUM = 50_000

Stratum = tuple[str, int]


class ArchiveSource(Protocol):
    def games(self, username: str, month: YearMonth) -> list[dict[str, Any]]: ...


class ChessComArchives:
    def __init__(self, client: ChessComClient) -> None:
        self._client = client

    def games(self, username: str, month: YearMonth) -> list[dict[str, Any]]:
        return fetch_monthly_archive(self._client, username, month)


def open_timelines(path: Path | None = None) -> KeyedJsonl:
    return KeyedJsonl(path or config.timelines_path(), lambda row: row["username"])


@dataclass
class CrawlStats:
    archives_read: int = 0
    players_visited: int = 0
    players_kept: int = 0
    too_few_games: int = 0
    outside_bands: int = 0
    stratum_full: int = 0
    failures: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def main_cadence(games: list[TimelineGame]) -> str:
    """The live cadence a player played most counted games at, blitz on a tie."""
    counts = Counter(game.time_class for game in games if game.counted)
    return max(config.LIVE_TIME_CLASSES, key=lambda name: (counts[name], name == "blitz"))


def player_rating(games: list[TimelineGame], cadence: str) -> int | None:
    """Median rating over the player's counted games of one cadence."""
    ratings = [game.rating for game in games if game.counted and game.time_class == cadence]
    ratings = [rating for rating in ratings if rating]
    return int(statistics.median(ratings)) if ratings else None


def stratum_label(stratum: Stratum) -> str:
    return f"{stratum[0]} {stratum[1]}"


class PlayerSampler:
    """Fills each (cadence, band) stratum with players read in full over the sampling months."""

    def __init__(
        self,
        source: ArchiveSource,
        timelines: KeyedJsonl,
        log: VisitedLog,
        *,
        rng: random.Random | None = None,
        per_stratum: int = config.PLAYERS_PER_STRATUM,
        max_requests: int = 20_000,
        stall_requests: int = 3_000,
        max_consecutive_failures: int = 10,
    ) -> None:
        self._source = source
        self._timelines = timelines
        self._log = log
        self._rng = rng or random.Random(0)
        self._per_stratum = per_stratum
        self._max_requests = max_requests
        self._stall_requests = stall_requests
        self._max_failures = max_consecutive_failures
        self._kept: Counter[Stratum] = Counter()
        self._frontier: dict[Stratum, list[str]] = defaultdict(list)
        self._revisit: deque[str] = deque()
        self._queued: set[str] = set()
        self._last_progress_at = 0
        self.stats = CrawlStats()

    # -- public API ---------------------------------------------------------

    @property
    def is_complete(self) -> bool:
        return all(self._kept[stratum] >= self._per_stratum for stratum in config.strata())

    @property
    def progress(self) -> dict[str, int]:
        return {stratum_label(stratum): self._kept[stratum] for stratum in config.strata()}

    def crawl(self, seeds: list[str], revisit: list[str] = ()) -> CrawlStats:
        """Walk from the seeds; the players of `revisit` are read before anyone else."""
        self._resume()
        self._revisit = deque(revisit)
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
                    "%d requests, %d visited, %d kept, strata %s",
                    self.stats.archives_read, self.stats.players_visited,
                    self.stats.players_kept, self.progress,
                )
        self._log.save()
        return self.stats

    def visit(self, username: str) -> bool:
        """Read a player's sampling months; keep them if they qualify. Returns whether kept."""
        self._log.add(username)
        self.stats.players_visited += 1
        raw_games: list[dict[str, Any]] = []
        for month in config.SAMPLING_WINDOW:
            raw_games += self._source.games(username, month)
            self.stats.archives_read += 1

        timeline = build_timeline(raw_games, username)
        self._queue_opponents(timeline)

        if sum(game.counted for game in timeline) < config.MIN_COUNTED_GAMES:
            self.stats.too_few_games += 1
            return False
        cadence = main_cadence(timeline)
        rating = player_rating(timeline, cadence)
        band = config.band_of(rating) if rating is not None else None
        if band is None:
            self.stats.outside_bands += 1
            return False
        if self._kept[(cadence, band)] >= self._per_stratum:
            self.stats.stratum_full += 1
            return False

        self._timelines.add({
            "username": username,
            "main_time_class": cadence,
            "rating": rating,
            "band": band,
            "games": [game.to_dict() for game in timeline],
        })
        self._kept[(cadence, band)] += 1
        self.stats.players_kept += 1
        self._last_progress_at = self.stats.archives_read
        return True

    # -- internals ----------------------------------------------------------

    def _resume(self) -> None:
        for row in self._timelines.read_all():
            self._kept[(row["main_time_class"], row["band"])] += 1
            self._queue_opponents([TimelineGame.from_dict(game) for game in row["games"]])

    def _next(self, seed_queue: deque[str]) -> str | None:
        """A player to read again, else a candidate from the stratum furthest
        from its quota, else a seed."""
        while self._revisit:
            username = self._revisit.popleft()
            if username not in self._log:
                return username
        wanting = sorted(
            (stratum for stratum in config.strata() if self._kept[stratum] < self._per_stratum),
            key=lambda stratum: (self._kept[stratum], self._rng.random()),
        )
        for stratum in wanting:
            frontier = self._frontier[stratum]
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
            if not game.counted:
                continue
            band = config.band_of(game.opponent_rating)
            if band is None or game.opponent in self._queued:
                continue
            frontier = self._frontier[(game.time_class, band)]
            if len(frontier) >= MAX_FRONTIER_PER_STRATUM:
                continue
            self._queued.add(game.opponent)
            frontier.append(game.opponent)


def open_history(path: Path | None = None) -> KeyedJsonl:
    """One batch of the history; `config.history_path()` is the first one."""
    return KeyedJsonl(path or config.history_path(), lambda row: row["username"])


def read_history(
    source: ArchiveSource,
    usernames: list[str],
    history: KeyedJsonl,
    months: tuple[YearMonth, ...] = config.HISTORY_BATCHES[0],
    *,
    max_consecutive_failures: int = 10,
) -> dict[str, int]:
    """Read `months` for each sampled player not stored yet, one line per player.

    A player is stored only once every month is read, so an interrupted run
    reads that player again and nothing else. Their sampling months, cadence and
    stratum are untouched: the history only adds games.
    """
    counts = {"players": 0, "archives_read": 0, "games": 0, "failures": 0}
    failures = 0
    pending = [username for username in usernames if username not in history]
    logger.info("%d players to read, %d stored already", len(pending), len(usernames) - len(pending))
    for index, username in enumerate(pending, start=1):
        raw_games: list[dict[str, Any]] = []
        try:
            for month in months:
                raw_games += source.games(username, month)
                counts["archives_read"] += 1
        except ApiError as exc:
            failures += 1
            counts["failures"] += 1
            logger.warning("skipping %s for now: %s", username, exc)
            if failures >= max_consecutive_failures:
                logger.error("the API looks unavailable, stopping")
                break
            continue
        failures = 0
        timeline = build_timeline(raw_games, username)
        history.add({
            "username": username,
            "months": [str(month) for month in months],
            "games": [game.to_dict() for game in timeline],
        })
        counts["players"] += 1
        counts["games"] += len(timeline)
        if index % 50 == 0:
            logger.info("%d/%d players, %d requests, %d games", index, len(pending),
                        counts["archives_read"], counts["games"])
    return counts


_USERNAME = re.compile(r'^\{"username": "([^"]+)"')


def _line_offsets(path: Path) -> dict[str, int]:
    """Where each player's line starts, read from its first key only."""
    offsets: dict[str, int] = {}
    if not path.exists():
        return offsets
    with path.open("rb") as handle:
        position = 0
        for line in handle:
            match = _USERNAME.match(line.decode("utf-8", errors="ignore"))
            if match and line.rstrip().endswith(b"}"):
                offsets.setdefault(match.group(1), position)
            position += len(line)
    return offsets


def iter_sample(
    timelines_path: Path | None = None, history_paths: list[Path] | None = None
) -> Iterator[dict[str, Any]]:
    """Each sampled player with their history joined, one player in memory at a time.

    The sampling months come from `timelines.jsonl`, the months before from each
    history batch the player is in. Games are merged by id and put in order;
    `history` is the number of batches joined.
    """
    if history_paths is None:
        history_paths = config.history_paths()
    batches = [(path, _line_offsets(path)) for path in history_paths]
    with ExitStack() as stack:
        handles = [(stack.enter_context(path.open("rb")), offsets)
                   for path, offsets in batches if offsets]
        for row in open_timelines(timelines_path).read_all():
            games = {game["game_id"]: game for game in row["games"]}
            joined = 0
            for handle, offsets in handles:
                offset = offsets.get(row["username"])
                if offset is None:
                    continue
                handle.seek(offset)
                for game in json.loads(handle.readline())["games"]:
                    games.setdefault(game["game_id"], game)
                joined += 1
            if joined:
                row["games"] = sorted(games.values(),
                                      key=lambda game: (game["start"] or game["end"], game["end"]))
            row["history"] = joined
            yield row
