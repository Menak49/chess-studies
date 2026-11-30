"""One player's games in order, and what came just before each of them.

A chess.com archive lists a month of games, each seen from both sides. This
module turns it into the sampled player's own timeline: one entry per live game,
from that player's side, with when it started and ended. `link` then reads the
timeline in order and gives each game its context: the result of the previous
game, how long the player waited before starting this one, its rank in the
session, the losing streak behind it, and both ratings as they stood before it.

chess.com archives give each side's rating *after* the game. A rating that
already contains the game's result cannot set its expectation, so the rating
before a game is read from the player's previous game in the same pool (same
cadence and rules), and the opponent's is the opponent's rating after the game
minus the opposite of the player's own change.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from typing import Any, Iterable

from chesslab.records import classify_result, count_plies
from chesslab.settings import OPENING_PLIES_SKIPPED
from tilt import config

STANDARD_START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

_HEADER = re.compile(r'^\[(\w+) "([^"]*)"\]', re.MULTILINE)
_CLOCK = re.compile(r"\[%clk (\d+):(\d+):(\d+(?:\.\d+)?)\]")


@dataclass(frozen=True)
class TimelineGame:
    """One live game, from the sampled player's side."""

    game_id: str
    url: str
    start: int | None
    end: int
    time_class: str
    time_control: str
    rules: str
    rated: bool
    colour: str
    rating: int | None
    opponent: str
    opponent_rating: int | None
    result: str
    result_code: str
    ply_count: int
    #: Rated standard chess with both ratings known: the game enters the
    #: result and time outcomes, at any live cadence.
    counted: bool
    #: Counted, at a cadence the engine scores (blitz, rapid), long enough.
    scorable: bool
    #: Mean seconds the player spent per move after the opening, from the clock.
    think_seconds: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TimelineGame":
        return cls(**{name: payload[name] for name in cls.__dataclass_fields__})


@dataclass(frozen=True)
class LinkedGame:
    """A game with the context the tilt question needs."""

    game: TimelineGame
    #: Seconds from the end of the previous game to the start of this one.
    gap_seconds: int | None
    session: int
    session_rank: int
    previous_result: str | None
    previous_game_id: str | None
    previous_result_code: str | None
    #: Consecutive losses just before this game, inside the session.
    loss_streak: int
    #: Whether the player started another game in the same session afterwards;
    #: None at the end of the window, where the answer is unknown.
    continued: bool | None
    #: The game just before, even across a break, and whether it was played in
    #: the same rating pool: the comparison that separates tilt from the rating.
    last_result: str | None = None
    last_same_pool: bool | None = None
    #: Both ratings before the game; None for a player's first game of a pool
    #: in the window, whose starting rating is unknown.
    pre_rating: int | None = None
    opponent_pre_rating: int | None = None


def parse_game(raw: dict[str, Any], username: str) -> TimelineGame | None:
    """The sampled player's view of an archived game, or None if it is not live."""
    if raw.get("time_class") not in config.LIVE_TIME_CLASSES:
        return None
    white, black = raw.get("white"), raw.get("black")
    if not isinstance(white, dict) or not isinstance(black, dict):
        return None
    if str(white.get("username", "")).lower() == username:
        colour, me, them = "white", white, black
    elif str(black.get("username", "")).lower() == username:
        colour, me, them = "black", black, white
    else:
        return None
    if not raw.get("end_time"):
        return None

    pgn = raw.get("pgn") or ""
    headers = dict(_HEADER.findall(pgn))
    ply_count = count_plies(pgn) if pgn else 0
    time_class = raw["time_class"]
    rules = str(raw.get("rules", ""))
    rated = bool(raw.get("rated"))
    counted = (
        rules == "chess"
        and rated
        and raw.get("initial_setup", STANDARD_START) == STANDARD_START
        and bool(me.get("rating"))
        and bool(them.get("rating"))
    )
    scorable = (
        counted
        and time_class in config.ENGINE_TIME_CLASSES
        and ply_count >= config.MIN_PLIES
    )
    time_control = str(raw.get("time_control", ""))
    return TimelineGame(
        game_id=raw.get("uuid") or raw["url"],
        url=raw.get("url", ""),
        start=start_epoch(headers),
        end=int(raw["end_time"]),
        time_class=time_class,
        time_control=time_control,
        rules=rules,
        rated=rated,
        colour=colour,
        rating=_int_or_none(me.get("rating")),
        opponent=str(them.get("username", "")).lower(),
        opponent_rating=_int_or_none(them.get("rating")),
        result=classify_result(str(me.get("result", ""))),
        result_code=str(me.get("result", "")),
        ply_count=ply_count,
        counted=counted,
        scorable=scorable,
        think_seconds=think_seconds(pgn, colour, time_control) if counted else None,
    )


def start_epoch(headers: dict[str, str]) -> int | None:
    """When the game started, from the `UTCDate` and `UTCTime` headers."""
    date, clock = headers.get("UTCDate"), headers.get("UTCTime")
    if not date or not clock:
        return None
    try:
        moment = datetime.strptime(f"{date} {clock}", "%Y.%m.%d %H:%M:%S")
    except ValueError:
        return None
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def think_seconds(pgn: str, colour: str, time_control: str) -> float | None:
    """Mean seconds one side spent per move, past the opening plies the engine skips.

    The clock after each move is in the PGN; the time a move took is the clock
    before it, plus the increment, minus the clock after it. Book moves are left
    out for the same reason the engine skips them.
    """
    base_text, _, increment_text = time_control.partition("+")
    try:
        base, increment = float(base_text), float(increment_text or 0)
    except ValueError:
        return None
    clocks = [int(h) * 3600 + int(m) * 60 + float(s) for h, m, s in _CLOCK.findall(pgn)]
    parity = 0 if colour == "white" else 1
    own = clocks[parity::2]
    spent: list[float] = []
    previous = base
    for index, clock in enumerate(own):
        ply = 2 * index + parity
        if ply >= OPENING_PLIES_SKIPPED:
            spent.append(max(0.0, previous + increment - clock))
        previous = clock
    if not spent:
        return None
    return sum(spent) / len(spent)


def build_timeline(raw_games: Iterable[dict[str, Any]], username: str) -> list[TimelineGame]:
    """The player's live games, in the order they were played, each once."""
    games: dict[str, TimelineGame] = {}
    for raw in raw_games:
        game = parse_game(raw, username)
        if game is not None:
            games[game.game_id] = game
    return sorted(games.values(), key=lambda game: (game.start or game.end, game.end))


def link(timeline: list[TimelineGame], window_start: int, window_end: int) -> list[LinkedGame]:
    """Give each game of a timeline its context.

    The previous game is the one just before in time, whatever its cadence.
    A gap of `SESSION_BREAK_SECONDS` or more, or a missing start time, opens a
    new session. Near the edges of the window the context is unknown rather than
    empty: the first game may follow one played the day before the window
    opened, and the last may have been followed by one after it closed.
    """
    linked: list[LinkedGame] = []
    session = 0
    rank = 0
    streak = 0
    previous: TimelineGame | None = None
    pool_rating: dict[tuple[str, str], int] = {}
    for game in timeline:
        gap = None
        if previous is not None and game.start is not None:
            gap = max(0, game.start - previous.end)
        new_session = gap is None or gap >= config.SESSION_BREAK_SECONDS
        at_left_edge = previous is None and (
            game.start is None or game.start - window_start < config.SESSION_BREAK_SECONDS
        )
        if new_session:
            session += 1
            rank = 1
            streak = 0
        else:
            rank += 1
            streak = streak + 1 if previous.result == "loss" else 0
        in_session = not new_session
        pool = (game.rules, game.time_class)
        pre_rating = pool_rating.get(pool)
        opponent_pre = None
        if pre_rating is not None and game.rating and game.opponent_rating:
            opponent_pre = game.opponent_rating + (game.rating - pre_rating)
        if game.rating:
            pool_rating[pool] = game.rating
        linked.append(
            LinkedGame(
                game=game,
                gap_seconds=gap,
                session=session,
                # A game at the very start of the window may not be the first of
                # its session; its rank is unknown and it is marked 0.
                session_rank=0 if at_left_edge else rank,
                previous_result=previous.result if in_session else None,
                previous_game_id=previous.game_id if in_session else None,
                previous_result_code=previous.result_code if in_session else None,
                loss_streak=streak,
                continued=None,
                last_result=previous.result if previous is not None else None,
                last_same_pool=(
                    (previous.rules, previous.time_class) == pool if previous is not None else None
                ),
                pre_rating=pre_rating if opponent_pre is not None else None,
                opponent_pre_rating=opponent_pre,
            )
        )
        previous = game

    # Whether each game was followed by another in the same session.
    for index, item in enumerate(linked):
        if index + 1 < len(linked):
            follower = linked[index + 1]
            linked[index] = replace(item, continued=follower.session == item.session)
        elif window_end - item.game.end >= config.SESSION_BREAK_SECONDS:
            linked[index] = replace(item, continued=False)
    return linked


def window_bounds(months: tuple = config.WINDOW) -> tuple[int, int]:
    """Epoch seconds of the start of the first month and the end of the last."""
    first, last = months[0], months[-1]
    start = datetime(first.year, first.month, 1, tzinfo=timezone.utc)
    following = datetime(last.year + last.month // 12, last.month % 12 + 1, 1, tzinfo=timezone.utc)
    return int(start.timestamp()), int(following.timestamp())


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

