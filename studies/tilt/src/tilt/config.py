"""The protocol of the study: which players, which games, what a session is.

The design is longitudinal, the reverse of elo-drift's: instead of a few games
from many players, it reads every game a player finished over a fixed window,
so that each game can be compared with the one just before it and with the
same player's other games.
"""

from __future__ import annotations

from pathlib import Path

from chesslab.settings import DATA_ROOT, YearMonth

STUDY_ROOT = Path(__file__).resolve().parents[2]
DATA = DATA_ROOT / "tilt"
REPORTS = STUDY_ROOT / "reports"
TABLES = REPORTS / "tables"
FIGURES = REPORTS / "figures"


# --- The window -------------------------------------------------------------

#: Two consecutive, complete months read in full for every sampled player. Two
#: rather than one so that a player has enough sessions, consecutive so that no
#: session is cut by a missing month (except at the window's two edges).
WINDOW: tuple[YearMonth, ...] = (YearMonth(2026, 9), YearMonth(2026, 10))


# --- The games --------------------------------------------------------------

#: Every live game enters a player's timeline, whatever its cadence, its rules
#: or whether it was rated: a loss at bullet or at Chess960 is still the game
#: just lost when the next one starts. Daily games are not sessions and stay out.
LIVE_TIME_CLASSES: tuple[str, ...] = ("bullet", "blitz", "rapid")

#: The outcome is the result: every rated standard game counts, at the three
#: cadences, and is compared with the expectation of both ratings before it.

#: An engine check covers part of the games: rated standard chess at a cadence
#: where move quality means something at depth 12, long enough to be scored.
ENGINE_TIME_CLASSES: tuple[str, ...] = ("blitz", "rapid")
MIN_PLIES = 20

#: A side scored on fewer moves than this says too little to enter the analysis.
MIN_MOVES_SCORED = 8


# --- Sessions ---------------------------------------------------------------

#: A gap of this long or more between the end of a game and the start of the
#: next one starts a new session. The game after a long break is not "the next
#: game" in any sense the tilt question means.
SESSION_BREAK_SECONDS = 30 * 60

#: How long the player waited before starting again, from the end of the
#: previous game to the start of this one, as (upper bound, label). The study
#: asks whether the effect of a loss depends on it: 30 seconds against 10 minutes.
#: Most games follow the previous one within seconds (chess.com's "new game"
#: button and pairing take about five), hence the two short bins.
GAP_BINS: tuple[tuple[int, str], ...] = (
    (10, "<10 s"),
    (30, "10-30 s"),
    (120, "30 s-2 min"),
    (600, "2-10 min"),
    (SESSION_BREAK_SECONDS, "10-30 min"),
)

#: Rank in the session is controlled as a dummy up to this rank, pooled beyond.
#: It is what separates tilt from fatigue: both lower the quality of late games.
MAX_SESSION_RANK = 10

#: Consecutive losses just before a game, pooled from this count on.
MAX_STREAK = 3

#: Breaks before the first game of a session, as (upper bound, label). A loss
#: lowers the rating, and if that made the next expectation too low the effect
#: would last across any break; tilt should fade. Comparing the loss effect
#: inside a session with its effect after a long break separates the two.
BREAK_BINS: tuple[tuple[int | None, str], ...] = (
    (2 * 3600, "30 min-2 h"),
    (12 * 3600, "2-12 h"),
    (None, "12 h+"),
)


# --- The sample -------------------------------------------------------------

#: Players are stratified on the cadence they play most (bullet, blitz or
#: rapid) and on their rating there, in 200-point bands, so that each cadence
#: and both weak and strong players are represented, not the crowded middle of
#: rapid alone.
RATING_MIN = 400
RATING_MAX = 2200
BAND_WIDTH = 200

#: Players wanted per (cadence, band) stratum.
PLAYERS_PER_STRATUM = 36

#: A player enters the sample only with this many counted games in the window:
#: a fixed effect per player needs several games to compare them with.
MIN_COUNTED_GAMES = 20

#: The rating groups of the report, as (low, high, label).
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


# --- Paths ------------------------------------------------------------------

def timelines_path() -> Path:
    """One line per sampled player: every live game of the window, in order."""
    return DATA / "raw" / "timelines.jsonl"


def first_sample_path() -> Path:
    """The first sample, stratified on blitz and rapid only. Its players are
    read again first, so that the engine scores of their games still join."""
    return DATA / "v1" / "timelines.jsonl"


def games_path() -> Path:
    """The games of the first sample sent to the engine, with their PGN."""
    return DATA / "raw" / "scored_games.jsonl"


def visited_path() -> Path:
    return DATA / "raw" / "visited.json"


def seed_cache_dir() -> Path:
    return DATA / "raw"


def crawl_stats_path() -> Path:
    return DATA / "raw" / "crawl_stats.json"


def evaluations_path() -> Path:
    return DATA / "processed" / "evaluations.csv"
