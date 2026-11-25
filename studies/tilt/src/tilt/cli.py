"""Command line entry point of the tilt study.

    collect   api.chess.com  -> data/tilt/raw/timelines.jsonl
    evaluate  Stockfish      -> data/tilt/processed/evaluations.csv (first sample only)
    report    both           -> studies/tilt/reports/ (tables, figures, report.md)

Every command resumes where the previous run stopped.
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
        seeds = load_seeds(client, config.seed_cache_dir(), window_bounds()[0], args.seed)
        stats = sampler.crawl(seeds, revisit)
    logger.info("done: %s, strata %s", stats.as_dict(), sampler.progress)
    config.crawl_stats_path().write_text(
        json.dumps({**stats.as_dict(), "strata": sampler.progress}, indent=2), encoding="utf-8"
    )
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

    evaluate = commands.add_parser("evaluate", help="score the first sample's runs with Stockfish")
    evaluate.add_argument("--engine", type=Path, default=settings.ENGINE_PATH)
    evaluate.add_argument("--workers", type=int, default=4)
    evaluate.add_argument("--limit", type=int, default=0, help="score at most this many games")
    evaluate.set_defaults(handler=run_evaluate)

    report = commands.add_parser("report", help="write the tables, figures and report")
    report.set_defaults(handler=run_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(args.verbose)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
