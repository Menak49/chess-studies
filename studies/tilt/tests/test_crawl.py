import random

from chesslab.store import GameStore, KeyedJsonl, VisitedLog
from tilt import config
from tilt.crawl import PlayerSampler, scored_run
from tilt.timeline import TimelineGame

PGN_MOVES = " ".join(f"{n}. Nf3 {{[%clk 0:03:00]}} {n}... Nf6 {{[%clk 0:03:00]}}" for n in range(1, 16))


def archive_game(owner, opponent, rating, opponent_rating, index):
    start = 1788300000 + index * 400
    pgn = f'[UTCDate "2026.09.02"]\n[UTCTime "00:00:00"]\n\n{PGN_MOVES} 1-0'
    return {
        "uuid": f"{owner}-{index}", "url": f"https://x/{owner}/{index}", "time_class": "blitz",
        "time_control": "180", "rules": "chess", "rated": True, "end_time": start + 300, "pgn": pgn,
        "white": {"username": owner, "rating": rating, "result": "win"},
        "black": {"username": opponent, "rating": opponent_rating, "result": "resigned"},
    }


class FakeSource:
    def __init__(self, players):
        self.players = players  # username -> (rating, games, opponent rating)
        self.calls = 0

    def games(self, username, month):
        self.calls += 1
        if username not in self.players or month != config.WINDOW[0]:
            return []
        rating, count, opponent_rating = self.players[username]
        return [archive_game(username, f"opp-of-{username}", rating, opponent_rating, i)
                for i in range(count)]


def sampler(tmp_path, players, per_band=1):
    timelines = KeyedJsonl(tmp_path / "t.jsonl", lambda row: row["username"])
    games = GameStore(tmp_path / "g.jsonl")
    return PlayerSampler(FakeSource(players), timelines, games, VisitedLog(tmp_path / "v.json"),
                         rng=random.Random(1), per_band=per_band), timelines, games


def test_a_player_is_kept_whole_or_not_at_all(tmp_path):
    crawler, timelines, games = sampler(tmp_path, {
        "busy": (1450, 80, 1450), "idle": (1450, 5, 1450), "late": (1460, 30, 1450),
    })
    assert crawler.visit("busy") is True
    assert crawler.visit("idle") is False  # too few scorable games
    assert crawler.visit("late") is False  # band 1400 already full
    stored = list(timelines.read_all())
    assert [row["username"] for row in stored] == ["busy"]
    assert stored[0]["band"] == 1400 and len(stored[0]["games"]) == 80
    assert len(games) == config.MAX_SCORED_GAMES_PER_PLAYER
    assert crawler.stats.too_few_games == 1 and crawler.stats.band_full == 1


def test_crawl_follows_opponents_into_the_bands_still_wanted(tmp_path):
    players = {"seed": (1450, 30, 650), "opp-of-seed": (650, 30, 1450)}
    crawler, timelines, _ = sampler(tmp_path, players)
    crawler.crawl(["seed"])
    assert {row["username"] for row in timelines.read_all()} == {"seed", "opp-of-seed"}


def test_scored_run_is_contiguous():
    games = [
        TimelineGame(str(i), "", i, i, "blitz", "180", "chess", True, "white", 1500, "x",
                     1500, "win", "win", 40, i % 3 != 0, None)
        for i in range(300)
    ]
    run = scored_run(games, random.Random(3))
    scorable = [game for game in games if game.scorable]
    assert len(run) == config.MAX_SCORED_GAMES_PER_PLAYER
    start = scorable.index(run[0])
    assert run == scorable[start:start + len(run)]
