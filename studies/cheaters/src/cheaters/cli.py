"""Command line entry point of the cheaters study.

    chesscom-games     tilt data + api.chess.com -> data/cheaters/raw/chesscom_games.jsonl
    chesscom-statuses  api.chess.com             -> data/cheaters/raw/chesscom_statuses.jsonl
    lichess-sample     lichess.org               -> data/cheaters/raw/lichess_players.jsonl
    lichess-games      lichess.org               -> data/cheaters/raw/lichess_games.jsonl
    lichess-statuses   lichess.org               -> data/cheaters/raw/lichess_statuses.jsonl
    report             data                      -> studies/cheaters/reports/

Every collecting command resumes where the previous run stopped.
"""

from __future__ import annotations

import argparse
import logging
import sys

from chesslab.store import KeyedJsonl
from cheaters import config


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )


def run_chesscom_games(args: argparse.Namespace) -> int:
    from chesslab.chesscom import ChessComClient
    from cheaters.chesscom import collect_players

    with ChessComClient() as client:
        count = collect_players(client, args.seed)
    logging.getLogger("chesscom-games").info("%d players stored", count)
    return 0


def run_chesscom_statuses(args: argparse.Namespace) -> int:
    from chesslab.chesscom import ChessComClient
    from cheaters.chesscom import exposure_opponents, lookup_statuses

    with ChessComClient() as client:
        count = lookup_statuses(client, exposure_opponents())
    logging.getLogger("chesscom-statuses").info("%d statuses stored", count)
    return 0


def run_lichess_sample(args: argparse.Namespace) -> int:
    from cheaters.lichess import LichessSampler, open_client

    with open_client() as client:
        LichessSampler(client, args.seed, args.max_visits).run()
    return 0


def run_lichess_games(args: argparse.Namespace) -> int:
    from cheaters.lichess import collect_follow_up, open_client

    with open_client() as client:
        count = collect_follow_up(client)
    logging.getLogger("lichess-games").info("%d players stored", count)
    return 0


def run_lichess_statuses(args: argparse.Namespace) -> int:
    from cheaters.lichess import STATUS_INTERVAL_SECONDS, lookup_statuses, open_client

    names: set[str] = set()
    for row in KeyedJsonl(config.games_path("lichess"), lambda row: row["username"]).read_all():
        names.update(game["opponent"] for game in row["games"] if game["counted"])
    with open_client(STATUS_INTERVAL_SECONDS) as client:
        count = lookup_statuses(client, sorted(names))
    logging.getLogger("lichess-statuses").info("%d statuses stored", count)
    return 0


def run_report(args: argparse.Namespace) -> int:
    from cheaters.report import write_report

    write_report()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cheaters", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler in (
        ("chesscom-games", run_chesscom_games),
        ("chesscom-statuses", run_chesscom_statuses),
        ("lichess-sample", run_lichess_sample),
        ("lichess-games", run_lichess_games),
        ("lichess-statuses", run_lichess_statuses),
        ("report", run_report),
    ):
        command = commands.add_parser(name)
        command.add_argument("--seed", type=int, default=0)
        command.add_argument("--max-visits", type=int, default=5_000)
        command.set_defaults(handler=handler)
    args = parser.parse_args(argv)
    configure_logging()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
