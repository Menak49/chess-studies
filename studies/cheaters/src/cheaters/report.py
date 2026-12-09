from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from cheaters import config
from cheaters.analysis import DAY, encounters_frame, exposure_rows, read_statuses

logger = logging.getLogger(__name__)

SITES = ("chesscom", "lichess")
SITE_NAMES = {"chesscom": "chess.com", "lichess": "Lichess"}
BOOTSTRAP = 1000


def ratio_interval(frame: pd.DataFrame, numerator: str, denominator: str,
                   seed: int = 0) -> tuple[float, float, float]:
    by_player = frame.groupby("player")[[numerator, denominator]].sum()
    total = by_player[denominator].sum()
    if total == 0:
        return np.nan, np.nan, np.nan
    point = by_player[numerator].sum() / total
    rng = np.random.default_rng(seed)
    values = by_player.to_numpy()
    draws = []
    for _ in range(BOOTSTRAP):
        sample = values[rng.integers(0, len(values), len(values))]
        if sample[:, 1].sum() > 0:
            draws.append(sample[:, 0].sum() / sample[:, 1].sum())
    low, high = np.percentile(draws, [2.5, 97.5])
    return point, low, high


def mean_interval(values: pd.Series, clusters: pd.Series, seed: int = 0) -> tuple[float, float, float]:
    frame = pd.DataFrame({"value": values.to_numpy(), "player": clusters.to_numpy(), "one": 1.0})
    return ratio_interval(frame, "value", "one", seed)


def groupings(frame: pd.DataFrame):
    for site in SITES:
        rows = frame[frame["site"] == site]
        if rows.empty:
            continue
        yield site, "all", "all", rows
        for cadence in config.CADENCES:
            yield site, cadence, "all", rows[rows["cadence"] == cadence]
        for level in config.LEVELS:
            yield site, "all", level, rows[rows["level"] == level]


def label(site: str, level: str) -> str:
    return "all" if level == "all" else f"{level} ({config.level_label(site, level)})"


def prevalence_table(games: pd.DataFrame) -> pd.DataFrame:
    games = games.assign(flagged_games=games["flagged"].astype(float),
                         closed_games=games["closed_other"].astype(float), one=1.0)
    rows = []
    for site, cadence, level, part in groupings(games):
        share, low, high = ratio_interval(part, "flagged_games", "one")
        per_player = part.groupby("player").agg(
            met=("flagged", "any"),
            opponents=("opponent", lambda names: names[part.loc[names.index, "flagged"]].nunique()),
        )
        rows.append({
            "site": SITE_NAMES[site], "cadence": cadence, "level": label(site, level),
            "players": part["player"].nunique(), "games": len(part),
            "games_vs_flagged": int(part["flagged"].sum()),
            "share_vs_flagged_pct": 100 * share, "ci_low": 100 * low, "ci_high": 100 * high,
            "share_vs_closed_other_pct": 100 * part["closed_other"].mean(),
            "players_meeting_one_pct": 100 * per_player["met"].mean(),
            "flagged_opponents_per_player": per_player["opponents"].mean(),
        })
    return pd.DataFrame(rows)


def results_table(games: pd.DataFrame) -> pd.DataFrame:
    rated = games.dropna(subset=["expected", "change"])
    rows = []
    for site, cadence, level, part in groupings(rated):
        for flagged, name in ((True, "future banned"), (False, "everyone else")):
            sub = part[part["flagged"] == flagged]
            if sub.empty:
                continue
            gap, low, high = mean_interval(sub["score"] - sub["expected"], sub["player"])
            rows.append({
                "site": SITE_NAMES[site], "cadence": cadence, "level": label(site, level),
                "opponent": name, "games": len(sub), "score_pct": 100 * sub["score"].mean(),
                "expected_pct": 100 * sub["expected"].mean(),
                "score_minus_expected_pct": 100 * gap, "ci_low": 100 * low, "ci_high": 100 * high,
                "mean_change": sub["change"].mean(),
            })
    return pd.DataFrame(rows)


def refund_rows(encounters: pd.DataFrame) -> pd.DataFrame:
    rows = encounters[encounters["observable"] & (encounters["refund_basis"] > 0)]
    return rows.assign(
        refund_net=rows["refunded"] - rows["placebo"],
        lag_days=(rows["closed_at"] - rows["last_end"]) / DAY,
    )


def refunds_table(encounters: pd.DataFrame) -> pd.DataFrame:
    lost = refund_rows(encounters)
    rows = []
    for site, cadence, level, part in groupings(lost):
        share, low, high = ratio_interval(part, "refund_net", "refund_basis")
        rows.append({
            "site": SITE_NAMES[site], "cadence": cadence, "level": label(site, level),
            "losses_to_banned": len(part), "points_lost": part["refund_basis"].sum(),
            "points_refunded": part["refunded"].sum(), "placebo_points": part["placebo"].sum(),
            "refunded_pct": 100 * share, "ci_low": 100 * low, "ci_high": 100 * high,
        })
    return pd.DataFrame(rows)


LAG_BINS = ((0, 7, "0-7 days"), (7, 30, "7-30 days"), (30, 90, "30-90 days"), (90, 10_000, "90+ days"))


def refunds_by_lag(encounters: pd.DataFrame) -> pd.DataFrame:
    lost = refund_rows(encounters)
    lost = lost[lost["site"] == "chesscom"]
    rows = []
    for low_day, high_day, name in LAG_BINS:
        part = lost[(lost["lag_days"] >= low_day) & (lost["lag_days"] < high_day)]
        if part.empty:
            continue
        share, low, high = ratio_interval(part, "refund_net", "refund_basis")
        rows.append({"site": "chess.com", "last_game_to_ban": name, "losses_to_banned": len(part),
                     "refunded_pct": 100 * share, "ci_low": 100 * low, "ci_high": 100 * high})
    return pd.DataFrame(rows)


def rating_scale(games: pd.DataFrame) -> dict[str, float]:
    rated = games.dropna(subset=["expected", "change"])
    surprise = rated["score"] - rated["expected"]
    rated = rated[surprise.abs() > 0.3]
    ratio = rated["change"] / (rated["score"] - rated["expected"])
    return ratio.groupby(rated["site"]).median().to_dict()


def lasting_deficit(loss_per_game: float, scale: float) -> float:
    return 1600 * loss_per_game / (scale * np.log(10))


def net_cost_table(games: pd.DataFrame, refunds: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    scales = rating_scale(games)
    players = games.groupby(["site", "player", "cadence", "level"]).agg(games=("score", "size")).reset_index()
    flagged = games[games["flagged"]].dropna(subset=["change"])
    change = flagged.groupby(["site", "player"])["change"].sum().rename("change_vs_flagged")
    players = players.join(change, on=["site", "player"]).fillna({"change_vs_flagged": 0.0})
    rows = []
    for site, cadence, level, part in groupings(players):
        before, low, high = mean_interval(part["change_vs_flagged"], part["player"])
        match = refunds[(refunds["site"] == SITE_NAMES[site]) & (refunds["cadence"] == cadence)
                        & (refunds["level"] == label(site, level))]
        share = match["refunded_pct"].squeeze() / 100 if len(match) else np.nan
        loss_per_game, loss_low, loss_high = ratio_interval(
            part.assign(loss=-part["change_vs_flagged"]), "loss", "games")
        rows.append({
            "site": SITE_NAMES[site], "cadence": cadence, "level": label(site, level),
            "players": len(part), "games_per_player": part["games"].mean(),
            "points_per_month_before_refunds": before, "before_ci_low": low, "before_ci_high": high,
            "refunded_pct": 100 * share,
            "points_per_month_after_refunds": before * (1 - share),
            "players_losing_20_or_more_pct": 100 * (part["change_vs_flagged"] <= -20).mean(),
            "loss_per_game": loss_per_game,
            "rating_scale": scales[site],
            "lasting_deficit_before_refunds": lasting_deficit(loss_per_game, scales[site]),
            "lasting_deficit_after_refunds": lasting_deficit(loss_per_game * (1 - share), scales[site]),
            "deficit_after_ci_low": lasting_deficit(loss_low * (1 - share), scales[site]),
            "deficit_after_ci_high": lasting_deficit(loss_high * (1 - share), scales[site]),
        })
    return pd.DataFrame(rows), players


def cadence_table(games: pd.DataFrame, encounters: pd.DataFrame) -> pd.DataFrame:
    rated = games.dropna(subset=["expected", "change"])
    lost = refund_rows(encounters)
    rows = []
    for site in SITES:
        for cadence in config.CADENCES:
            part = games[(games["site"] == site) & (games["pool"] == cadence)]
            if part.empty:
                continue
            counted = part.assign(flagged_games=part["flagged"].astype(float), one=1.0)
            share, share_low, share_high = ratio_interval(counted, "flagged_games", "one")
            scored = rated[(rated["site"] == site) & (rated["pool"] == cadence)]
            against = scored[scored["flagged"]]
            gap, gap_low, gap_high = mean_interval(against["score"] - against["expected"], against["player"])
            refunds = lost[(lost["site"] == site) & (lost["pool"] == cadence)]
            refunded, refunded_low, refunded_high = ratio_interval(refunds, "refund_net", "refund_basis")
            per_player = scored.assign(loss=-scored["change"].where(scored["flagged"], 0.0), one=1.0)
            loss, loss_low, loss_high = ratio_interval(per_player, "loss", "one")
            scale = rating_scale(scored)[site]
            kept = 1 - refunded
            banned = encounters[(encounters["site"] == site) & (encounters["pool"] == cadence)]
            banned = banned.dropna(subset=["closed_at"])
            lag = (banned["closed_at"] - banned["last_end"]) / DAY
            rows.append({
                "site": SITE_NAMES[site], "cadence": cadence,
                "players": part["player"].nunique(), "games": len(part),
                "games_vs_flagged": int(part["flagged"].sum()),
                "share_vs_flagged_pct": 100 * share, "share_ci_low": 100 * share_low,
                "share_ci_high": 100 * share_high,
                "share_vs_closed_other_pct": 100 * part["closed_other"].mean(),
                "flagged_opponents": part.loc[part["flagged"], "opponent"].nunique(),
                "score_minus_expected_pct": 100 * gap, "score_ci_low": 100 * gap_low,
                "score_ci_high": 100 * gap_high,
                "days_last_game_to_ban_median": lag.median(),
                "ban_within_7_days_pct": 100 * (lag <= 7).mean() if len(lag) else np.nan,
                "losses_to_banned": len(refunds), "refunded_pct": 100 * refunded,
                "refunded_ci_low": 100 * refunded_low, "refunded_ci_high": 100 * refunded_high,
                "loss_per_game": loss, "rating_scale": scale,
                "lasting_deficit_after_refunds": lasting_deficit(loss * kept, scale),
                "deficit_ci_low": lasting_deficit(loss_low * kept, scale),
                "deficit_ci_high": lasting_deficit(loss_high * kept, scale),
            })
    return pd.DataFrame(rows)


def timing_table(encounters: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for site in SITES:
        part = encounters[encounters["site"] == site]
        if part.empty:
            continue
        refunded = part[part["refund_at"].notna()]
        delay = (refunded["refund_at"] - refunded["last_end"]) / DAY
        row = {
            "site": SITE_NAMES[site],
            "banned_opponents": part["opponent"].nunique(),
            "losses_with_refund_seen": len(refunded),
            "days_last_game_to_refund_median": delay.median(),
            "days_last_game_to_refund_p90": delay.quantile(0.9),
        }
        if site == "chesscom":
            closed = part.dropna(subset=["closed_at"])
            lag = (closed["closed_at"] - closed["last_end"]) / DAY
            row.update({
                "days_last_game_to_ban_median": lag.median(),
                "days_last_game_to_ban_p25": lag.quantile(0.25),
                "days_last_game_to_ban_p75": lag.quantile(0.75),
                "ban_within_7_days_pct": 100 * (lag <= 7).mean(),
                "ban_after_90_days_pct": 100 * (lag > 90).mean(),
                "ban_after_data_end_pct": 100 * (closed["closed_at"] >= config.follow_up_bounds()[1]).mean(),
            })
        rows.append(row)
    return pd.DataFrame(rows)


def events_table(events: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for site in SITES:
        part = events[events["site"] == site]
        if part.empty:
            continue
        players = games.loc[games["site"] == site, "player"].nunique()
        row = {"site": SITE_NAMES[site], "positive_jumps": len(part),
               "points": part["amount"].sum(), "per_player": len(part) / players}
        if site == "lichess":
            row["attributed_to_flagged_pct"] = 100 * part["attributed"].astype(float).mean()
        rows.append(row)
    return pd.DataFrame(rows)


def write_report() -> list[Path]:
    config.TABLES.mkdir(parents=True, exist_ok=True)
    all_games, all_encounters, all_events = [], [], []
    statuses = {}
    summary = {}
    for site in SITES:
        if not config.games_path(site).exists() or not config.statuses_path(site).exists():
            logger.warning("no data for %s yet", site)
            continue
        statuses[site] = read_statuses(site)
        games, encounters, events = exposure_rows(site, statuses[site])
        logger.info("%s: %d exposure games, %d encounters", site, len(games), len(encounters))
        all_games.append(games)
        all_encounters += encounters
        all_events += events
    games = pd.concat(all_games, ignore_index=True)
    summary["statuses_known_pct"] = (100 * games.groupby("site")["known"].mean()).round(2).to_dict()
    games = games[games["known"]]
    encounters = encounters_frame(all_encounters, statuses)
    events = pd.DataFrame(all_events)
    refunds = refunds_table(encounters)
    net, per_player = net_cost_table(games, refunds)
    tables = {
        "prevalence": prevalence_table(games),
        "results_vs_flagged": results_table(games),
        "refunds": refunds,
        "refunds_by_lag": refunds_by_lag(encounters),
        "net_cost": net,
        "timing": timing_table(encounters),
        "rating_jumps": events_table(events, games),
        "by_cadence": cadence_table(games, encounters),
    }
    written = []
    for name, table in tables.items():
        path = config.TABLES / f"{name}.csv"
        table.round(3).to_csv(path, index=False)
        written.append(path)
    summary.update({
        "players": games.groupby("site")["player"].nunique().to_dict(),
        "exposure_games": games.groupby("site").size().to_dict(),
    })
    path = config.TABLES / "summary.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    written.append(path)
    encounters.to_csv(config.DATA / "processed_encounters.csv", index=False)
    per_player.to_csv(config.DATA / "processed_players.csv", index=False)
    written.append(write_figure())
    written.append(write_cadence_figure())
    for table in written:
        logger.info("wrote %s", table)
    return written


COLOURS = {"chess.com": "#257de0", "Lichess": "#f47230"}
INK, SECONDARY, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

PANELS = (
    ("prevalence", "share_vs_flagged_pct", "ci_low", "ci_high",
     "Games against a\nfuture-banned account (%)", "{:.1f}%"),
    ("refunds", "refunded_pct", "ci_low", "ci_high",
     "Points lost to them\nthat came back (%)", "{:.0f}%"),
    ("net_cost", "lasting_deficit_after_refunds", "deficit_after_ci_low", "deficit_after_ci_high",
     "Rating points a player lacks\nat any time, after refunds", "{:.1f}"),
)

CADENCE_PANELS = (
    ("by_cadence", "share_vs_flagged_pct", "share_ci_low", "share_ci_high",
     "Games against a\nfuture-banned account (%)", "{:.1f}%"),
    ("by_cadence", "score_minus_expected_pct", "score_ci_low", "score_ci_high",
     "Score against them minus\nthe Elo expectation (points of %)", "{:.1f}"),
    ("by_cadence", "refunded_pct", "refunded_ci_low", "refunded_ci_high",
     "Points lost to them\nthat came back (%)", "{:.0f}%"),
    ("by_cadence", "lasting_deficit_after_refunds", "deficit_ci_low", "deficit_ci_high",
     "Rating points a player lacks\nat any time, after refunds", "{:.1f}"),
)


def first_value(values: pd.Series) -> float:
    return float(values.iloc[0]) if len(values) else np.nan


def level_rows(frame: pd.DataFrame, level: str) -> pd.DataFrame:
    frame = frame[(frame["cadence"] == "all") & (frame["level"] != "all")]
    return frame[frame["level"].str.startswith(level)]


def cadence_rows(frame: pd.DataFrame, cadence: str) -> pd.DataFrame:
    return frame[frame["cadence"] == cadence]


def draw_bars(axis, frame: pd.DataFrame, categories, pick, column: str, low_column: str,
              high_column: str, fmt: str) -> None:
    width = 0.38
    for offset, site in ((-width / 2, "chess.com"), (width / 2, "Lichess")):
        rows = frame[frame["site"] == site]
        picked = [pick(rows, category) for category in categories]
        values = [first_value(part[column]) for part in picked]
        lows = [first_value(part[low_column]) for part in picked]
        highs = [first_value(part[high_column]) for part in picked]
        positions = np.arange(len(categories)) + offset
        axis.bar(positions, values, width - 0.04, color=COLOURS[site], label=site,
                 edgecolor="white", linewidth=1)
        axis.vlines(positions, lows, highs, color=SECONDARY, linewidth=1)
        for position, value, low, high in zip(positions, values, lows, highs):
            if pd.isna(value):
                continue
            shown = 0.0 if abs(value) < 0.05 else value
            if shown < 0:
                anchor, shift, align = min(value, low), -3, "top"
            else:
                anchor, shift, align = max(value, high, 0), 3, "bottom"
            axis.annotate(fmt.format(shown), (position + 0.02, anchor), xytext=(0, shift),
                          textcoords="offset points", ha="center", va=align,
                          fontsize=8.5, color=INK)


def style_axis(axis, categories, title: str) -> None:
    axis.set_title(title, fontsize=10, color=INK, loc="left")
    axis.set_xticks(range(len(categories)), categories, fontsize=9, color=SECONDARY)
    axis.axhline(0, color=AXIS, linewidth=1)
    axis.grid(axis="y", color=GRID, linewidth=0.6)
    axis.set_axisbelow(True)
    for side in ("top", "right", "left", "bottom"):
        axis.spines[side].set_visible(False)
    axis.tick_params(axis="x", length=0)
    axis.tick_params(axis="y", colors=SECONDARY, labelsize=8, length=0)
    axis.margins(y=0.15)


def bar_figure(panels, categories, pick, footnote: str, name: str, width: float) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    config.FIGURES.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(1, len(panels), figsize=(width, 4.2))
    for axis, (table, column, low_column, high_column, title, fmt) in zip(axes, panels):
        frame = pd.read_csv(config.TABLES / f"{table}.csv")
        draw_bars(axis, frame, categories, pick, column, low_column, high_column, fmt)
        style_axis(axis, categories, title)
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    figure.text(0.01, 0.01, footnote, fontsize=8, color=SECONDARY)
    figure.tight_layout(rect=(0, 0.05, 1, 1))
    path = config.FIGURES / f"{name}.png"
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def write_figure() -> Path:
    levels = list(config.LEVELS)
    bands = ", ".join(
        f"{level}: chess.com {config.level_label('chesscom', level)} / Lichess {config.level_label('lichess', level)}"
        for level in levels
    )
    footnote = f"Level of the player in July 2026. {bands}. Grey lines: 95% intervals."
    return bar_figure(PANELS, levels, level_rows, footnote, "summary", 12)


def write_cadence_figure() -> Path:
    footnote = "Cadence of the game, every rated game of July 2026. Grey lines: 95% intervals."
    return bar_figure(CADENCE_PANELS, list(config.CADENCES), cadence_rows, footnote, "by_cadence", 15)
