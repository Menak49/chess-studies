import random

from chesslab.store import KeyedJsonl, VisitedLog
from tilt import config
from tilt.crawl import PlayerSampler, iter_sample, open_history, read_history

PGN_MOVES = " ".join(f"{n}. Nf3 {{[%clk 0:03:00]}} {n}... Nf6 {{[%clk 0:03:00]}}" for n in range(1, 16))


def archive_game(owner, opponent, rating, opponent_rating, index, time_class="blitz"):
    start = 1788300000 + index * 400
    pgn = f'[UTCDate "2026.09.02"]\n[UTCTime "00:00:00"]\n\n{PGN_MOVES} 1-0'
    return {
        "uuid": f"{owner}-{index}", "url": f"https://x/{owner}/{index}", "time_class": time_class,
        "time_control": "180", "rules": "chess", "rated": True, "end_time": start + 300, "pgn": pgn,
        "white": {"username": owner, "rating": rating, "result": "win"},
        "black": {"username": opponent, "rating": opponent_rating, "result": "resigned"},
    }


class FakeSource:
    def __init__(self, players):
        self.players = players  # username -> (rating, games, opponent rating[, cadence])
        self.calls = 0

    def games(self, username, month):
        self.calls += 1
        if username not in self.players or month != config.SAMPLING_WINDOW[0]:
            return []
        rating, count, opponent_rating, *cadence = self.players[username]
        return [archive_game(username, f"opp-of-{username}", rating, opponent_rating, i, *cadence)
                for i in range(count)]


def sampler(tmp_path, players, per_stratum=1):
    timelines = KeyedJsonl(tmp_path / "t.jsonl", lambda row: row["username"])
    return PlayerSampler(FakeSource(players), timelines, VisitedLog(tmp_path / "v.json"),
                         rng=random.Random(1), per_stratum=per_stratum), timelines


def test_a_player_is_kept_whole_or_not_at_all(tmp_path):
    crawler, timelines = sampler(tmp_path, {
        "busy": (1450, 80, 1450), "idle": (1450, 5, 1450), "late": (1460, 30, 1450),
        "fast": (1460, 30, 1450, "bullet"),
    })
    assert crawler.visit("busy") is True
    assert crawler.visit("idle") is False  # too few counted games
    assert crawler.visit("late") is False  # blitz 1400 already full
    assert crawler.visit("fast") is True  # bullet 1400 is another stratum
    stored = list(timelines.read_all())
    assert [row["username"] for row in stored] == ["busy", "fast"]
    assert stored[0]["band"] == 1400 and len(stored[0]["games"]) == 80
    assert stored[1]["main_time_class"] == "bullet"
    assert crawler.stats.too_few_games == 1 and crawler.stats.stratum_full == 1


def test_crawl_follows_opponents_into_the_bands_still_wanted(tmp_path):
    players = {"seed": (1450, 30, 650), "opp-of-seed": (650, 30, 1450)}
    crawler, timelines = sampler(tmp_path, players)
    crawler.crawl(["seed"])
    assert {row["username"] for row in timelines.read_all()} == {"seed", "opp-of-seed"}


def test_players_to_revisit_come_before_the_walk(tmp_path):
    players = {"seed": (1450, 30, 650), "old": (1050, 30, 1050)}
    crawler, timelines = sampler(tmp_path, players)
    crawler.crawl(["seed"], revisit=["old"])
    assert [row["username"] for row in timelines.read_all()][0] == "old"


class HistorySource:
    """Archives of the months before the sampling window: earlier, different games."""

    def __init__(self, players):
        self.players = players  # username -> games per history month
        self.calls = []

    def games(self, username, month):
        self.calls.append((username, month))
        if username not in self.players or month != config.HISTORY_MONTHS[0]:
            return []
        games = [archive_game(username, "old-opp", 1400, 1400, i) for i in range(self.players[username])]
        for game in games:  # moved four months back, with their own ids
            game["uuid"] = "early-" + game["uuid"]
            game["end_time"] -= 120 * 86400
            game["pgn"] = game["pgn"].replace("2026.09.02", "2026.05.04")
        return games


def test_history_adds_earlier_games_and_the_sample_reads_them_joined(tmp_path):
    crawler, timelines = sampler(tmp_path, {"busy": (1450, 30, 1450), "fast": (1460, 30, 1450, "bullet")})
    crawler.visit("busy")
    crawler.visit("fast")
    history = open_history(tmp_path / "h.jsonl")
    source = HistorySource({"busy": 12})
    counts = read_history(source, ["busy"], history)
    assert counts["players"] == 1 and counts["games"] == 12
    assert len(source.calls) == len(config.HISTORY_BATCHES[0])

    rows = {row["username"]: row for row in iter_sample(tmp_path / "t.jsonl", [tmp_path / "h.jsonl"])}
    busy = rows["busy"]
    assert busy["history"] == 1 and len(busy["games"]) == 42
    assert busy["games"][0]["game_id"].startswith("early-")
    starts = [(game["start"] or game["end"]) for game in busy["games"]]
    assert starts == sorted(starts)
    assert busy["main_time_class"] == "blitz" and busy["band"] == 1400  # stratum untouched
    assert rows["fast"]["history"] == 0 and len(rows["fast"]["games"]) == 30

    # A second run reads only the players still missing.
    again = HistorySource({"busy": 12, "fast": 3})
    read_history(again, ["busy", "fast"], open_history(tmp_path / "h.jsonl"))
    assert {username for username, _ in again.calls} == {"fast"}


def test_each_history_batch_is_its_own_file_and_all_are_joined(tmp_path):
    crawler, _ = sampler(tmp_path, {"busy": (1450, 30, 1450)})
    crawler.visit("busy")
    newer = config.HISTORY_BATCHES[0]
    read_history(HistorySource({"busy": 12}), ["busy"], open_history(tmp_path / "a.jsonl"), newer)

    class OlderSource(HistorySource):
        def games(self, username, month):
            games = super().games(username, newer[0] if month == older[0] else None)
            for game in games:
                game["uuid"] = "older-" + game["uuid"]
                game["end_time"] -= 365 * 86400
            return games

    older = config.HISTORY_BATCHES[-1]
    source = OlderSource({"busy": 5})
    read_history(source, ["busy"], open_history(tmp_path / "b.jsonl"), older)
    assert len(source.calls) == len(older)

    paths = [tmp_path / "a.jsonl", tmp_path / "b.jsonl", tmp_path / "missing.jsonl"]
    busy = next(iter_sample(tmp_path / "t.jsonl", paths))
    assert busy["history"] == 2 and len(busy["games"]) == 47
    assert busy["games"][0]["game_id"].startswith("older-")
