"""Command line entry point of the tilt study.

    collect   api.chess.com  -> data/tilt/raw/timelines.jsonl (sampling months)
    history   api.chess.com  -> data/tilt/raw/history_from_<month>.jsonl (earlier months)
    evaluate  Stockfish      -> data/tilt/processed/evaluations.csv (first sample only)
    report    both           -> studies/tilt/reports/ (tables, figures)
    figures   reports/tables -> studies/tilt/reports/figures/ (no data needed)
    personal  one named player, outside the sample -> data/tilt/processed/personal/

collect, history and evaluate resume where the previous run stopped.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from pathlib import Path

from chesslab import settings
from tilt import config


def configure_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )


def run_collect(args: argparse.Namespace) -> int:
    from chesslab.chesscom import ChessComClient
    from chesslab.store import VisitedLog
    from tilt.crawl import ChessComArchives, PlayerSampler, open_timelines
    from tilt.seeds import load_seeds
    from tilt.timeline import window_bounds

    logger = logging.getLogger("collect")
    timelines = open_timelines()
    logger.info("%d players stored so far", len(timelines))
    first = config.first_sample_path()
    revisit = [row["username"] for row in open_timelines(first).read_all()] if first.exists() else []
    with ChessComClient(min_interval_seconds=args.min_interval) as client:
        sampler = PlayerSampler(
            ChessComArchives(client), timelines, VisitedLog(config.visited_path()),
            rng=random.Random(args.seed), per_stratum=args.per_stratum,
            max_requests=args.max_requests,
        )
        seeds = load_seeds(client, config.seed_cache_dir(), window_bounds(config.SAMPLING_WINDOW)[0],
                           args.seed)
        stats = sampler.crawl(seeds, revisit)
    logger.info("done: %s, strata %s", stats.as_dict(), sampler.progress)
    config.crawl_stats_path().write_text(
        json.dumps({**stats.as_dict(), "strata": sampler.progress}, indent=2), encoding="utf-8"
    )
    return 0


def run_history(args: argparse.Namespace) -> int:
    from chesslab.chesscom import ChessComClient
    from tilt.crawl import ChessComArchives, open_history, open_timelines, read_history

    logger = logging.getLogger("history")
    usernames = [row["username"] for row in open_timelines().read_all()]
    with ChessComClient(min_interval_seconds=args.min_interval) as client:
        for batch in config.HISTORY_BATCHES:
            logger.info("%d sampled players, reading %s to %s", len(usernames), batch[0], batch[-1])
            counts = read_history(ChessComArchives(client), usernames,
                                  open_history(config.history_path(batch)), batch)
            logger.info("batch done: %s", counts)
    return 0


def run_evaluate(args: argparse.Namespace) -> int:
    from chesslab.engine.results import EvaluationWriter
    from chesslab.engine.runner import evaluate_corpus
    from chesslab.store import GameStore

    records = list(GameStore(config.games_path()).read_all())
    if args.limit:
        records = records[: args.limit]
    evaluate_corpus(records, EvaluationWriter(config.evaluations_path()),
                    engine_path=args.engine, workers=args.workers)
    return 0


def run_report(args: argparse.Namespace) -> int:
    from tilt.report import generate_report

    for path in generate_report():
        logging.getLogger("report").info("wrote %s", path)
    return 0


def run_figures(args: argparse.Namespace) -> int:
    from tilt.report import generate_figures

    for path in generate_figures():
        logging.getLogger("figures").info("wrote %s", path)
    return 0


def run_personal(args: argparse.Namespace) -> int:
    from chesslab.chesscom import ChessComClient
    from tilt.crawl import ChessComArchives
    from tilt.personal import open_personal, personal_dir, personal_effects, personal_profile, read_player

    logger = logging.getLogger("personal")
    store = open_personal()
    username = args.username.lower()
    row = next((row for row in store.read_all() if row["username"] == username), None)
    if row is None:
        with ChessComClient() as client:
            row = read_player(ChessComArchives(client), username)
        store.add(row)
    counted = sum(game["counted"] for game in row["games"])
    logger.info("%s: %d live games, %d counted, mostly %s at %s",
                username, len(row["games"]), counted, row["main_time_class"], row["rating"])
    effects = personal_effects(row)
    personal_dir().mkdir(parents=True, exist_ok=True)
    path = personal_dir() / f"{username}.csv"
    effects.to_csv(path, index=False)
    logger.info("wrote %s", path)
    profile = personal_profile(effects)
    if not profile.empty:
        path = personal_dir() / f"{username}_profile.csv"
        profile.to_csv(path, index=False)
        for row in profile.itertuples():
            logger.info("%s: shrunk loss effect %.4f, P(below zero) %.2f, more affected than %.0f%% "
                        "of the sample", row.outcome, row.shrunk, row.p_negative, 100 * row.percentile)
        logger.info("wrote %s", path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tilt", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)

    collect = commands.add_parser("collect", help="sample players and read their window")
    collect.add_argument("--per-stratum", type=int, default=config.PLAYERS_PER_STRATUM)
    collect.add_argument("--max-requests", type=int, default=20_000)
    collect.add_argument("--min-interval", type=float, default=0.0)
    collect.add_argument("--seed", type=int, default=20260901)
    collect.set_defaults(handler=run_collect)

    history = commands.add_parser("history", help="read the sampled players' earlier months")
    history.add_argument("--min-interval", type=float, default=0.0)
    history.set_defaults(handler=run_history)

    evaluate = commands.add_parser("evaluate", help="score the first sample's runs with Stockfish")
    evaluate.add_argument("--engine", type=Path, default=settings.ENGINE_PATH)
    evaluate.add_argument("--workers", type=int, default=4)
    evaluate.add_argument("--limit", type=int, default=0, help="score at most this many games")
    evaluate.set_defaults(handler=run_evaluate)

    report = commands.add_parser("report", help="write the tables and figures")
    report.set_defaults(handler=run_report)

    figures = commands.add_parser("figures", help="redraw the figures from the tables in reports/")
    figures.set_defaults(handler=run_figures)

    personal = commands.add_parser("personal", help="measure one named player, outside the sample")
    personal.add_argument("username")
    personal.set_defaults(handler=run_personal)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(args.verbose)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
