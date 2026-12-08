from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from typing import Any, Iterator

import pandas as pd

from chesslab.store import KeyedJsonl
from cheaters import config
from cheaters.games import SCORE, PoolGame, pool_games

DAY = 86_400


@dataclass
class Statuses:
    flagged: set[str] = field(default_factory=set)
    closed_other: set[str] = field(default_factory=set)
    known: set[str] = field(default_factory=set)
    last_online: dict[str, int] = field(default_factory=dict)


def read_statuses(site: str) -> Statuses:
    statuses = Statuses()
    for row in KeyedJsonl(config.statuses_path(site), lambda row: row["username"]).read_all():
        name = row["username"]
        statuses.known.add(name)
        if site == "chesscom":
            if row["status"] == config.CHESSCOM_FLAG:
                statuses.flagged.add(name)
                if row.get("last_online"):
                    statuses.last_online[name] = int(row["last_online"])
            elif row["status"] == "not_found" or str(row["status"]).startswith("closed"):
                statuses.closed_other.add(name)
        else:
            if row["tos_violation"]:
                statuses.flagged.add(name)
            elif row["disabled"] or not row["found"]:
                statuses.closed_other.add(name)
    return statuses


def read_players(site: str) -> Iterator[dict[str, Any]]:
    yield from KeyedJsonl(config.games_path(site), lambda row: row["username"]).read_all()


@dataclass
class Encounter:
    site: str
    player: str
    cadence: str
    level: str
    pool: str
    opponent: str
    games: int
    lost_games: int
    points_lost: float
    net_change: float
    first_end: int
    last_end: int
    refund_basis: float = 0.0
    refunded: float = 0.0
    placebo: float = 0.0
    observable: bool = False
    refund_at: int | None = None


def exposure_rows(site: str, statuses: Statuses) -> tuple[pd.DataFrame, list[Encounter], list[dict]]:
    start, end = config.month_bounds(config.EXPOSURE_MONTH)
    rows: list[dict[str, Any]] = []
    encounters: list[Encounter] = []
    events: list[dict[str, Any]] = []
    for player in read_players(site):
        level = config.level_of(site, player["band"])
        pools = pool_games(site, player["games"])
        for pool, games in pools.items():
            exposure = [game for game in games if start <= game.end < end]
            for game in exposure:
                rows.append({
                    "site": site,
                    "player": player["username"],
                    "cadence": player["cadence"],
                    "level": level,
                    "pool": pool,
                    "opponent": game.opponent,
                    "known": game.opponent in statuses.known,
                    "flagged": game.opponent in statuses.flagged,
                    "closed_other": game.opponent in statuses.closed_other,
                    "score": SCORE[game.result],
                    "expected": game.expected,
                    "change": game.change,
                })
            pool_encounters = encounters_in(site, player, level, pool, exposure, statuses)
            pool_events = attribute(site, games, pool_encounters, statuses)
            encounters += pool_encounters
            events += [{**event, "site": site, "player": player["username"], "level": level,
                        "cadence": player["cadence"], "pool": pool} for event in pool_events]
    return pd.DataFrame(rows), encounters, events


def encounters_in(site: str, player: dict, level: str, pool: str, exposure: list[PoolGame],
                  statuses: Statuses) -> list[Encounter]:
    by_opponent: dict[str, list[PoolGame]] = {}
    for game in exposure:
        if game.opponent in statuses.flagged and game.change is not None:
            by_opponent.setdefault(game.opponent, []).append(game)
    found = []
    for opponent, games in by_opponent.items():
        losses = [game for game in games if game.change < 0]
        found.append(Encounter(
            site=site,
            player=player["username"],
            cadence=player["cadence"],
            level=level,
            pool=pool,
            opponent=opponent,
            games=len(games),
            lost_games=len(losses),
            points_lost=-sum(game.change for game in losses),
            net_change=sum(game.change for game in games),
            first_end=min(game.end for game in games),
            last_end=max(game.end for game in games),
        ))
    return found


def positive_events(site: str, games: list[PoolGame]) -> list[tuple[PoolGame, PoolGame]]:
    threshold = config.ADJUSTMENT_THRESHOLD[site]
    return [
        (previous, game)
        for previous, game in zip(games, games[1:])
        if game.adjustment is not None and game.adjustment >= threshold
    ]


def jump_events(site: str, games: list[PoolGame]) -> list[tuple[PoolGame, PoolGame]]:
    threshold = config.ADJUSTMENT_THRESHOLD[site]
    return [
        (previous, game)
        for previous, game in zip(games, games[1:])
        if game.adjustment is not None and abs(game.adjustment) >= threshold
    ]


def attribute(site: str, games: list[PoolGame], encounters: list[Encounter],
              statuses: Statuses) -> list[dict[str, Any]]:
    if site == "lichess":
        return attribute_lichess(games, encounters, statuses)
    return attribute_chesscom(games, encounters, statuses)


def lost_to(games: list[PoolGame], opponent: str, until: int | None = None) -> float:
    return -sum(
        game.change for game in games
        if game.opponent == opponent and game.change is not None and game.change < 0
        and (until is None or game.end <= until)
    )


def attribute_lichess(games: list[PoolGame], encounters: list[Encounter],
                      statuses: Statuses) -> list[dict[str, Any]]:
    window = config.LICHESS_REFUND_DAYS * DAY
    by_opponent = {encounter.opponent: encounter for encounter in encounters}
    for encounter in encounters:
        encounter.refund_basis = lost_to(games, encounter.opponent)
        encounter.observable = True
    events = []
    for previous, game in jump_events("lichess", games):
        eligible: dict[str, float] = {}
        for candidate in games:
            if candidate.start >= game.start:
                break
            if (
                candidate.opponent in statuses.flagged
                and candidate.change is not None
                and candidate.change < 0
                and not candidate.provisional
                and candidate.start >= previous.end - window
            ):
                eligible[candidate.opponent] = eligible.get(candidate.opponent, 0.0) - candidate.change
        total = sum(eligible.values())
        for opponent, lost in eligible.items():
            if opponent in by_opponent:
                encounter = by_opponent[opponent]
                share = abs(game.adjustment) * lost / total
                if game.adjustment > 0:
                    encounter.refunded = min(encounter.refund_basis, encounter.refunded + share)
                    encounter.refund_at = encounter.refund_at or game.start
                else:
                    encounter.placebo = min(encounter.refund_basis, encounter.placebo + share)
        if game.adjustment > 0:
            events.append({"amount": game.adjustment, "after": previous.end, "before": game.start,
                           "attributed": bool(eligible)})
    return events


def attribute_chesscom(games: list[PoolGame], encounters: list[Encounter],
                       statuses: Statuses) -> list[dict[str, Any]]:
    starts = [game.start for game in games]
    for encounter in encounters:
        closed = statuses.last_online.get(encounter.opponent)
        if closed is None:
            continue
        index = bisect.bisect_left(starts, closed)
        if index < 2 or index >= len(games):
            continue
        after, before = games[index].adjustment, games[index - 1].adjustment
        if after is None or before is None:
            continue
        lost = lost_to(games, encounter.opponent, closed)
        encounter.refund_basis = lost
        encounter.refunded = min(max(after, 0.0), lost)
        encounter.placebo = min(max(before, 0.0), lost)
        encounter.observable = True
        if after >= config.ADJUSTMENT_THRESHOLD["chesscom"]:
            encounter.refund_at = games[index].start
    return [{"amount": game.adjustment, "after": previous.end, "before": game.start,
             "attributed": None} for previous, game in positive_events("chesscom", games)]


def encounters_frame(encounters: list[Encounter], statuses_by_site: dict[str, Statuses]) -> pd.DataFrame:
    frame = pd.DataFrame([encounter.__dict__ for encounter in encounters])
    if frame.empty:
        return frame
    frame["closed_at"] = [
        statuses_by_site[site].last_online.get(opponent)
        for site, opponent in zip(frame["site"], frame["opponent"])
    ]
    return frame
