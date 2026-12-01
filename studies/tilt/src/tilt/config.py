from __future__ import annotations

from pathlib import Path

from chesslab.settings import DATA_ROOT, YearMonth

STUDY_ROOT = Path(__file__).resolve().parents[2]
DATA = DATA_ROOT / "tilt"
REPORTS = STUDY_ROOT / "reports"
TABLES = REPORTS / "tables"
FIGURES = REPORTS / "figures"

SAMPLING_WINDOW: tuple[YearMonth, ...] = (YearMonth(2026, 9), YearMonth(2026, 10))


def month_range(first: YearMonth, last: YearMonth) -> tuple[YearMonth, ...]:
    months = []
    year, month = first.year, first.month
    while (year, month) <= (last.year, last.month):
        months.append(YearMonth(year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return tuple(months)


WINDOW: tuple[YearMonth, ...] = month_range(YearMonth(2024, 11), YearMonth(2026, 10))

HISTORY_BATCHES: tuple[tuple[YearMonth, ...], ...] = (
    month_range(YearMonth(2026, 5), YearMonth(2026, 8)),
    month_range(YearMonth(2025, 11), YearMonth(2026, 4)),
    month_range(YearMonth(2024, 11), YearMonth(2025, 10)),
)
HISTORY_MONTHS: tuple[YearMonth, ...] = tuple(month for batch in HISTORY_BATCHES for month in batch)

DRIFT_PERIOD_MONTHS = 6

LIVE_TIME_CLASSES: tuple[str, ...] = ("bullet", "blitz", "rapid")

ENGINE_TIME_CLASSES: tuple[str, ...] = ("blitz", "rapid")
MIN_PLIES = 20

MIN_MOVES_SCORED = 8

SESSION_BREAK_SECONDS = 30 * 60

GAP_BINS: tuple[tuple[int, str], ...] = (
    (10, "<10 s"),
    (30, "10-30 s"),
    (120, "30 s-2 min"),
    (600, "2-10 min"),
    (SESSION_BREAK_SECONDS, "10-30 min"),
)

MAX_SESSION_RANK = 10

MAX_STREAK = 3

BREAK_BINS: tuple[tuple[int | None, str], ...] = (
    (2 * 3600, "30 min-2 h"),
    (12 * 3600, "2-12 h"),
    (None, "12 h+"),
)

RATING_MIN = 400
RATING_MAX = 2200
BAND_WIDTH = 200

PLAYERS_PER_STRATUM = 36

MIN_COUNTED_GAMES = 20

REPORT_GROUPS: tuple[tuple[int, int, str], ...] = (
    (400, 1000, "400-999"),
    (1000, 1600, "1000-1599"),
    (1600, 2200, "1600-2199"),
)


def band_of(rating: int) -> int | None:
    if not RATING_MIN <= rating < RATING_MAX:
        return None
    return RATING_MIN + (rating - RATING_MIN) // BAND_WIDTH * BAND_WIDTH


def bands() -> tuple[int, ...]:
    return tuple(range(RATING_MIN, RATING_MAX, BAND_WIDTH))


def strata() -> tuple[tuple[str, int], ...]:
    return tuple((cadence, band) for cadence in LIVE_TIME_CLASSES for band in bands())


def break_bin(gap: float) -> str | None:
    if gap < SESSION_BREAK_SECONDS:
        return None
    for bound, label in BREAK_BINS:
        if bound is None or gap < bound:
            return label
    return None


def report_group(rating: float) -> str | None:
    for low, high, label in REPORT_GROUPS:
        if low <= rating < high:
            return label
    return None


def timelines_path() -> Path:
    return DATA / "raw" / "timelines.jsonl"


def first_sample_path() -> Path:
    return DATA / "v1" / "timelines.jsonl"


def games_path() -> Path:
    return DATA / "raw" / "scored_games.jsonl"


def visited_path() -> Path:
    return DATA / "raw" / "visited.json"


def seed_cache_dir() -> Path:
    return DATA / "raw"


def crawl_stats_path() -> Path:
    return DATA / "raw" / "crawl_stats.json"


def evaluations_path() -> Path:
    return DATA / "processed" / "evaluations.csv"


def player_profiles_path() -> Path:
    return DATA / "processed" / "player_profiles.csv"


def history_path(batch: tuple[YearMonth, ...] = HISTORY_BATCHES[0]) -> Path:
    return DATA / "raw" / f"history_from_{batch[0]}.jsonl"


def history_paths() -> list[Path]:
    return [history_path(batch) for batch in HISTORY_BATCHES]
