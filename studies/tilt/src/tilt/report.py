"""Tables and figures of the study, rebuilt from whatever has been collected.

The outcomes that need no engine (result, time per move, behaviour) cover
every counted game; accuracy and blunders cover the games the engine scored.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from tilt import config  # noqa: E402
from tilt.analysis import (  # noqa: E402
    OUTCOMES,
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
from tilt.crawl import open_timelines  # noqa: E402
from tilt.dataset import build_frame, read_evaluations  # noqa: E402

logger = logging.getLogger(__name__)

#: One series per panel, so one hue: the blue of the repository's other figures.
MARK, INK, MUTED, GRID = "#1c5cab", "#2b2b2b", "#6b6b6b", "#e6e6e3"


def load_frame() -> tuple[pd.DataFrame, list[dict]]:
    timelines = list(open_timelines().read_all())
    frame = build_frame(timelines, read_evaluations(config.evaluations_path()))
    return frame, timelines


def generate_report() -> list[Path]:
    frame, timelines = load_frame()
    if frame.empty:
        logger.warning("no player collected yet")
        return []
    config.TABLES.mkdir(parents=True, exist_ok=True)
    config.FIGURES.mkdir(parents=True, exist_ok=True)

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

    summary = sample_summary(frame, timelines)
    summary["rating_points_per_accuracy_point"] = {
        cadence: round(value, 1) for cadence, value in accuracy_scale(frame).items()
    }
    path = config.TABLES / "sample.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    written.append(path)

    for outcome in OUTCOMES:
        figure = plot_panels(frames, outcome, config.FIGURES / f"{outcome}.png")
        if figure is not None:
            written.append(figure)
    return written


def _csv(frame: pd.DataFrame, path: Path) -> Path:
    frame.to_csv(path, index=False)
    return path


def plot_panels(frames: dict[str, pd.DataFrame], outcome: str, path: Path) -> Path | None:
    """The effect of a loss on one outcome, broken down five ways."""
    panels = [
        ("by_gap", "Wait before the next game"),
        ("by_streak", "Losses in a row"),
        ("persistence", "Inside a session or after a break"),
        ("by_cadence", "Cadence"),
        ("by_rating_group", "Player rating"),
    ]
    data = []
    for name, title in panels:
        table = frames.get(name, pd.DataFrame())
        if table.empty:
            continue
        rows = table[(table["outcome"] == outcome) & ~table["term"].str.contains("minus")]
        if not rows.empty:
            data.append((title, rows))
    if not data:
        return None

    label = OUTCOMES[outcome][1]
    columns = min(3, len(data))
    lines = -(-len(data) // columns)
    fig, grid = plt.subplots(lines, columns, figsize=(4.4 * columns, 3.4 * lines), sharey=True,
                             squeeze=False)
    axes = list(grid.flat)
    for axis in axes[len(data):]:
        axis.set_visible(False)
    for axis, (title, rows) in zip(axes, data):
        positions = range(len(rows))
        if outcome == "log_think":  # a log difference reads as a percentage
            rows = rows.assign(**{column: rows[column] * 100 for column in ("estimate", "ci_low", "ci_high")})
        axis.axhline(0, color=MUTED, linewidth=1)
        axis.vlines(positions, rows["ci_low"], rows["ci_high"], color=MARK, linewidth=2)
        axis.plot(positions, rows["estimate"], "o", color=MARK, markersize=7)
        axis.set_xticks(list(positions), rows["term"], fontsize=9, color=INK)
        axis.set_title(title, fontsize=10, color=INK, loc="left")
        axis.grid(axis="y", color=GRID, linewidth=0.8)
        axis.set_axisbelow(True)
        for spine in ("top", "right"):
            axis.spines[spine].set_visible(False)
        for spine in ("left", "bottom"):
            axis.spines[spine].set_color(MUTED)
        axis.tick_params(colors=MUTED)
    for line in range(lines):
        axes[line * columns].set_ylabel(f"after a loss minus after a win\n{label}", fontsize=9,
                                        color=INK)
    fig.text(0.01, 0.01, "Within-player estimates with 95% intervals, errors clustered by player.",
             fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
