from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from chesslab.settings import DATA_ROOT, YearMonth

STUDY_ROOT = Path(__file__).resolve().parents[2]
DATA = DATA_ROOT / "cheaters"
RAW = DATA / "raw"
REPORTS = STUDY_ROOT / "reports"
TABLES = REPORTS / "tables"
FIGURES = REPORTS / "figures"

EXPOSURE_MONTH = YearMonth(2026, 7)
FOLLOW_UP_MONTHS: tuple[YearMonth, ...] = (
    YearMonth(2026, 6), YearMonth(2026, 7), YearMonth(2026, 8),
    YearMonth(2026, 9), YearMonth(2026, 10), YearMonth(2026, 11),
)
LICHESS_FOLLOW_UP_MONTHS: tuple[YearMonth, ...] = (YearMonth(2026, 8),)
LICHESS_REFUND_DAYS = 5

CADENCES: tuple[str, ...] = ("bullet", "blitz", "rapid")
BAND_WIDTH = 200
BAND_COUNT = 9
FIRST_BAND = {"chesscom": 400, "lichess": 800}

PLAYERS_PER_STRATUM = 12
MIN_EXPOSURE_GAMES = 20

LEVELS: tuple[str, ...] = ("low", "middle", "high")

CHESSCOM_FLAG = "closed:fair_play_violations"

ADJUSTMENT_THRESHOLD = {"chesscom": 2.0, "lichess": 1.0}
MAX_NEGATIVE_JUMP_SHARE = 0.02

TILT_TIMELINES = DATA_ROOT / "tilt" / "raw" / "timelines.jsonl"
TILT_HISTORY = DATA_ROOT / "tilt" / "raw" / "history_from_2026-05.jsonl"
LICHESS_SEEDS = DATA_ROOT / "elo-drift" / "raw" / "conversion" / "lichess_users.jsonl"


def epoch(month: YearMonth) -> int:
    return int(datetime(month.year, month.month, 1, tzinfo=timezone.utc).timestamp())


def next_month(month: YearMonth) -> YearMonth:
    return YearMonth(month.year + month.month // 12, month.month % 12 + 1)


def month_bounds(month: YearMonth) -> tuple[int, int]:
    return epoch(month), epoch(next_month(month))


def follow_up_bounds() -> tuple[int, int]:
    return epoch(FOLLOW_UP_MONTHS[0]), epoch(next_month(FOLLOW_UP_MONTHS[-1]))


def bands(site: str) -> tuple[int, ...]:
    first = FIRST_BAND[site]
    return tuple(first + BAND_WIDTH * index for index in range(BAND_COUNT))


def band_of(site: str, rating: float | None) -> int | None:
    if rating is None:
        return None
    first = FIRST_BAND[site]
    index = int((rating - first) // BAND_WIDTH)
    if not 0 <= index < BAND_COUNT:
        return None
    return first + index * BAND_WIDTH


def level_of(site: str, band: int) -> str:
    index = (band - FIRST_BAND[site]) // BAND_WIDTH
    return LEVELS[min(index // 3, 2)]


def level_label(site: str, level: str) -> str:
    first = FIRST_BAND[site] + LEVELS.index(level) * 3 * BAND_WIDTH
    return f"{first}-{first + 3 * BAND_WIDTH - 1}"


def strata(site: str) -> tuple[tuple[str, int], ...]:
    return tuple((cadence, band) for cadence in CADENCES for band in bands(site))


def players_path(site: str) -> Path:
    return RAW / f"{site}_players.jsonl"


def games_path(site: str) -> Path:
    return RAW / f"{site}_games.jsonl"


def statuses_path(site: str) -> Path:
    return RAW / f"{site}_statuses.jsonl"


def visited_path(site: str) -> Path:
    return RAW / f"{site}_visited.json"
