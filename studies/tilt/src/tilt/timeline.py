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
    counted: bool
    scorable: bool
    think_seconds: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TimelineGame":
        return cls(**{name: payload[name] for name in cls.__dataclass_fields__})


@dataclass(frozen=True)
class LinkedGame:
    game: TimelineGame
    gap_seconds: int | None
    session: int
    session_rank: int
    previous_result: str | None
    previous_game_id: str | None
    previous_result_code: str | None
    loss_streak: int
    continued: bool | None
    last_result: str | None = None
    last_same_pool: bool | None = None
    pre_rating: int | None = None
    opponent_pre_rating: int | None = None


def parse_game(raw: dict[str, Any], username: str) -> TimelineGame | None:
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
    date, clock = headers.get("UTCDate"), headers.get("UTCTime")
    if not date or not clock:
        return None
    try:
        moment = datetime.strptime(f"{date} {clock}", "%Y.%m.%d %H:%M:%S")
    except ValueError:
        return None
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def think_seconds(pgn: str, colour: str, time_control: str) -> float | None:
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
    games: dict[str, TimelineGame] = {}
    for raw in raw_games:
        game = parse_game(raw, username)
        if game is not None:
            games[game.game_id] = game
    return sorted(games.values(), key=lambda game: (game.start or game.end, game.end))


def link(timeline: list[TimelineGame], window_start: int, window_end: int) -> list[LinkedGame]:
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

    for index, item in enumerate(linked):
        if index + 1 < len(linked):
            follower = linked[index + 1]
            linked[index] = replace(item, continued=follower.session == item.session)
        elif window_end - item.game.end >= config.SESSION_BREAK_SECONDS:
            linked[index] = replace(item, continued=False)
    return linked


def window_bounds(months: tuple = config.WINDOW) -> tuple[int, int]:
    first, last = months[0], months[-1]
    start = datetime(first.year, first.month, 1, tzinfo=timezone.utc)
    following = datetime(last.year + last.month // 12, last.month % 12 + 1, 1, tzinfo=timezone.utc)
    return int(start.timestamp()), int(following.timestamp())


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

