"""Tables and figures of the study, rebuilt from whatever has been collected.

The outcomes that need no engine (result, time per move, behaviour) cover
every counted game; accuracy and blunders cover the games the engine scored.
Accuracy is a check on a small sample, so it has tables but no figure: the
figures show the result, in Elo points, and the time per move.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from tilt import config  # noqa: E402
from tilt.analysis import (  # noqa: E402
    accuracy_scale,
    behaviour,
    by_cadence,
    by_gap,
    by_group,
    by_opponent,
    by_streak,
    describe,
    form_control,
    gap_contrast,
    main_effects,
    persistence,
    sample_summary,
)
from tilt.crawl import iter_sample  # noqa: E402
from tilt.dataset import build_frame, read_evaluations  # noqa: E402
from tilt.profiles import profiles  # noqa: E402

logger = logging.getLogger(__name__)

#: One series per panel, so one hue: the blue of the repository's other figures.
MARK, INK, MUTED, GRID = "#1c5cab", "#2b2b2b", "#6b6b6b", "#e6e6e3"

#: Elo points per point of score in an even game: the slope of the Elo curve
#: at 50% is ln(10) / 400 x 0.25, so 0.01 of score is about 7 points.
ELO_PER_SCORE = 400 / (math.log(10) * 0.25)

#: The outcomes drawn: scale, unit, file name and headline.
FIGURE_OUTCOMES = {
    "surplus": (ELO_PER_SCORE, "Elo points", "result.png",
                "How much worse the game after a loss goes than the game after a win, in Elo points"),
    "log_think": (100.0, "% of time per move", "time_per_move.png",
                  "How much faster the game after a loss is played than the game after a win"),
}

RATING_NOTE = ("Measured against the player's rating after the previous game: the points lost in that "
               "loss are already counted, the gap comes on top. ")

#: The breakdowns: table, panel title, axis label.
PANELS = [
    ("by_gap", "By the wait before the next game", "time between the end of the last game and the next"),
    ("by_streak", "By the number of losses in a row", "losses in a row before the game"),
    ("persistence", "Inside a session, or after a break", "time since the last game"),
    ("by_cadence", "By cadence", ""),
    ("by_rating_group", "By the player's rating", "rating"),
]


def load_frame() -> tuple[pd.DataFrame, list[dict]]:
    """The analysis frame, and a few facts per player for the sample summary.

    Timelines are streamed: only one player's games are held at a time.
    """
    players: list[dict] = []

    def stream():
        for row in iter_sample():
            players.append({"username": row["username"], "main_time_class": row["main_time_class"],
                            "live_games": len(row["games"]), "history": row["history"]})
            yield row

    frame = build_frame(stream(), read_evaluations(config.evaluations_path()))
    with_history = sum(player["history"] == len(config.HISTORY_BATCHES) for player in players)
    if config.HISTORY_BATCHES and with_history < len(players):
        logger.warning("%d of %d players have every history batch (%s to %s): run `history` first",
                       with_history, len(players), config.WINDOW[0], config.HISTORY_BATCHES[0][-1])
    return frame, players


def generate_report() -> list[Path]:
    frame, players = load_frame()
    if frame.empty:
        logger.warning("no player collected yet")
        return []
    config.TABLES.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    tables = {
        "main_effects": main_effects(frame),
        "form_control": form_control(frame),
        "by_gap": by_gap(frame),
        "gap_contrast": gap_contrast(frame),
        "by_streak": by_streak(frame),
        "by_opponent": by_opponent(frame),
        "by_rating_group": by_group(frame),
        "by_cadence": by_cadence(frame),
        "persistence": persistence(frame),
        "behaviour": behaviour(frame),
    }
    frames = {}
    for name, rows in tables.items():
        frames[name] = pd.DataFrame([row.as_dict() for row in rows])
        written.append(_csv(frames[name], config.TABLES / f"{name}.csv"))
    written.append(_csv(describe(frame), config.TABLES / "raw_means.csv"))

    summary = sample_summary(frame, players)
    summary["rating_points_per_accuracy_point"] = {
        cadence: round(value, 1) for cadence, value in accuracy_scale(frame).items()
    }
    path = config.TABLES / "sample.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    written.append(path)

    cross_half, profile_tables = write_profiles(frame)
    written += profile_tables
    written += write_figures(frames, cross_half)
    return written


def generate_figures() -> list[Path]:
    """The figures alone, redrawn from the tables already in reports/tables/."""
    names = ["main_effects", "by_gap", "by_streak", "persistence", "by_cadence", "by_rating_group"]
    frames = {name: pd.read_csv(config.TABLES / f"{name}.csv", dtype={"term": str}) for name in names}
    cross_half = pd.read_csv(config.TABLES / "profiles_cross_half.csv", dtype={"term": str})
    return write_figures(frames, cross_half)


def write_figures(frames: dict[str, pd.DataFrame], cross_half: pd.DataFrame) -> list[Path]:
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    written = []
    for outcome, (_, _, name, _) in FIGURE_OUTCOMES.items():
        figure = plot_panels(frames, outcome, config.FIGURES / name)
        if figure is not None:
            written.append(figure)
    if not cross_half.empty:
        written.append(plot_profiles(cross_half, config.FIGURES / "profiles.png"))
    return written


def write_profiles(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[Path]]:
    """The player-by-player reading. Per-player rows name players: kept under data/."""
    reading = profiles(frame)
    cross_half = pd.DataFrame([row.as_dict() for row in reading.cross_half])
    written = [
        _csv(reading.spread, config.TABLES / "profiles_spread.csv"),
        _csv(reading.half_split, config.TABLES / "profiles_half_split.csv"),
        _csv(cross_half, config.TABLES / "profiles_cross_half.csv"),
        _csv(reading.traits, config.TABLES / "profiles_traits.csv"),
    ]
    config.player_profiles_path().parent.mkdir(parents=True, exist_ok=True)
    reading.players.round(5).to_csv(config.player_profiles_path(), index=False)
    return cross_half, written


def _csv(frame: pd.DataFrame, path: Path) -> Path:
    frame.to_csv(path, index=False)
    return path


def _style(axis) -> None:
    axis.grid(axis="y", color=GRID, linewidth=0.8)
    axis.set_axisbelow(True)
    for spine in ("top", "right"):
        axis.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        axis.spines[spine].set_color(MUTED)
    axis.tick_params(colors=MUTED)


def _value_label(value: float, outcome: str) -> str:
    if outcome == "surplus":
        return f"{value:+.0f}"
    return f"{value:+.1f}%"


def _draw_effects(axis, rows: pd.DataFrame, labels: list[str], outcome: str) -> None:
    """Points with their 95% intervals, each labelled with its value."""
    scale = FIGURE_OUTCOMES[outcome][0]
    positions = list(range(len(rows)))
    estimates = rows["estimate"].to_numpy() * scale
    lows = rows["ci_low"].to_numpy() * scale
    highs = rows["ci_high"].to_numpy() * scale
    axis.axhline(0, color=MUTED, linewidth=1)
    axis.vlines(positions, lows, highs, color=MARK, linewidth=2)
    axis.plot(positions, estimates, "o", color=MARK, markersize=7)
    for position, estimate in zip(positions, estimates):
        axis.annotate(_value_label(estimate, outcome), (position, estimate), xytext=(7, 0),
                      textcoords="offset points", va="center", fontsize=9, color=INK)
    axis.set_xticks(positions, labels, fontsize=9, color=INK)
    axis.set_xlim(-0.5, len(positions) - 0.3)
    _style(axis)


def plot_panels(frames: dict[str, pd.DataFrame], outcome: str, path: Path) -> Path | None:
    """The effect of a loss on one outcome, broken down five ways."""
    _, unit, _, headline = FIGURE_OUTCOMES[outcome]
    data = []
    for name, title, xlabel in PANELS:
        table = frames.get(name, pd.DataFrame())
        if table.empty:
            continue
        terms = table["term"].astype(str)
        rows = table[(table["outcome"] == outcome) & ~terms.str.contains("minus")]
        if not rows.empty:
            data.append((title, xlabel, rows))
    if not data:
        return None

    average = None
    main = frames.get("main_effects", pd.DataFrame())
    if not main.empty:
        overall = main[(main["outcome"] == outcome) & (main["term"] == "loss")]
        if not overall.empty:
            average = overall["estimate"].iloc[0] * FIGURE_OUTCOMES[outcome][0]

    columns = min(3, len(data))
    lines = -(-len(data) // columns)
    fig, grid = plt.subplots(lines, columns, figsize=(4.6 * columns, 3.7 * lines), sharey=True,
                             squeeze=False)
    axes = list(grid.flat)
    for axis in axes[len(data):]:
        axis.axis("off")
    for axis, (title, xlabel, rows) in zip(axes, data):
        _draw_effects(axis, rows, [str(term) for term in rows["term"]], outcome)
        if average is not None:
            axis.axhline(average, color=MARK, linewidth=1, linestyle=(0, (4, 3)), alpha=0.5)
        axis.set_title(title, fontsize=10, color=INK, loc="left")
        axis.set_xlabel(xlabel, fontsize=8, color=MUTED)
    for line in range(lines):
        axes[line * columns].set_ylabel(f"after a loss, compared with after a win\n{unit}",
                                        fontsize=9, color=INK)

    if len(data) < len(axes):
        reading = "Below 0: the player does worse after a loss." if outcome == "surplus" else \
            "Below 0: the player plays faster after a loss."
        if average is not None:
            reading = (f"Dashed line: the average over every\ngame played in a session, "
                       f"{_value_label(average, outcome)}.\n\n{reading}")
        axes[-1].text(0.05, 0.85, reading, fontsize=9, color=INK, va="top",
                      transform=axes[-1].transAxes, wrap=True)

    fig.suptitle(headline, fontsize=11, color=INK, x=0.01, ha="left")
    note = RATING_NOTE if outcome == "surplus" else ""
    fig.text(0.01, 0.01, f"{note}Each player is compared with themselves. Bars: 95% intervals.",
             fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_profiles(cross_half: pd.DataFrame, path: Path) -> Path:
    """The loss effect in one half of the window, by the player's third in the other half."""
    panels = [
        ("grouped on surplus", "surplus",
         "Result: those who tilted most in the other\nmonths still tilt most"),
        ("grouped on log_think", "log_think",
         "Speed: those who sped up most in the other\nmonths still speed up most"),
        ("grouped on log_think", "surplus",
         "Result, by speed-up: those who speed up\ndo not lose more"),
    ]
    xlabels = {
        "grouped on surplus": "players by their tilt in the other months",
        "grouped on log_think": "players by their speed-up in the other months",
    }
    fig, axes = plt.subplots(1, len(panels), figsize=(4.6 * len(panels), 4.0))
    for axis, (model, outcome, title) in zip(axes, panels):
        rows = cross_half[(cross_half["model"] == model) & (cross_half["outcome"] == outcome)
                          & ~cross_half["term"].astype(str).str.contains("minus")]
        labels = [f"{term} affected" if term != "middle" else "middle" for term in rows["term"]]
        _draw_effects(axis, rows, labels, outcome)
        axis.set_title(title, fontsize=10, color=INK, loc="left")
        axis.set_xlabel(xlabels[model], fontsize=8, color=MUTED)
        axis.set_ylabel(f"after a loss, compared with after a win\n{FIGURE_OUTCOMES[outcome][1]}",
                        fontsize=9, color=INK)
    # The two result panels on one scale, so their thirds compare by eye.
    result_axes = [axis for axis, panel in zip(axes, panels) if panel[1] == "surplus"]
    low = min(axis.get_ylim()[0] for axis in result_axes)
    high = max(axis.get_ylim()[1] for axis in result_axes)
    for axis in result_axes:
        axis.set_ylim(low, high)
    fig.suptitle("Do the same players tilt in both halves of the window?",
                 fontsize=11, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.01, "Halves are alternate months; thirds are formed inside each cadence. "
             "Below 0: worse, or faster, after a loss. Bars: 95% intervals.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
