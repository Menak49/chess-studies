"""Starting accounts for the walk.

Seeds only start it: as soon as their games have filled the frontier, the
sampler draws from the opponent graph. They are members of large club rosters
who had joined before the window opened, in a shuffled order fixed by the seed.
"""

from __future__ import annotations

import json
import logging
import random
from pathlib import Path

from chesslab.chesscom import ChessComClient, fetch_club_members_with_dates

logger = logging.getLogger(__name__)

SEED_CLUBS: tuple[str, ...] = (
    "team-usa", "team-england", "team-germany", "team-spain", "team-brazil",
    "team-netherlands", "team-poland", "team-france", "team-australia",
    "team-sweden", "team-india", "team-canada",
)


def load_seeds(client: ChessComClient, cache_dir: Path, before_epoch: int, seed: int) -> list[str]:
    pool = _load_pool(client, cache_dir)
    seeds = sorted(name for name, joined in pool if joined and joined < before_epoch)
    random.Random(seed).shuffle(seeds)
    logger.info("%d seeds", len(seeds))
    return seeds


def _load_pool(client: ChessComClient, cache_dir: Path) -> list[tuple[str, int]]:
    cache = cache_dir / "seed_pool.json"
    if cache.exists():
        return [tuple(item) for item in json.loads(cache.read_text(encoding="utf-8"))]
    members: dict[str, int] = {}
    for club in SEED_CLUBS:
        roster = fetch_club_members_with_dates(client, club)
        for name, joined in roster:
            members[name] = min(members.get(name, joined), joined)
        logger.info("club %s: %d members", club, len(roster))
    pool = sorted(members.items())
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(pool), encoding="utf-8")
    return pool
