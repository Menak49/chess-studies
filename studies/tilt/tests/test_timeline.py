from tilt import config
from tilt.timeline import TimelineGame, build_timeline, link, parse_game, start_epoch, think_seconds

PGN = (
    '[Event "Live Chess"]\n[UTCDate "2026.09.02"]\n[UTCTime "10:00:00"]\n\n'
    "1. e4 {[%clk 0:03:00]} 1... e5 {[%clk 0:02:59]} 2. Nf3 {[%clk 0:02:58]} 2... Nc6 {[%clk 0:02:57]} "
    "3. Bc4 {[%clk 0:02:56]} 3... Bc5 {[%clk 0:02:55]} 4. c3 {[%clk 0:02:54]} 4... Nf6 {[%clk 0:02:53]} "
    "5. d4 {[%clk 0:02:44]} 5... exd4 {[%clk 0:02:33]} 1-0"
)


def raw(white="me", black="them", result="win", start="10:00:00", end=1788343300, time_class="blitz",
        rated=True, rules="chess", pgn=None):
    text = (pgn or PGN).replace('[UTCTime "10:00:00"]', f'[UTCTime "{start}"]')
    other = {"win": "resigned", "resigned": "win", "agreed": "agreed"}.get(result, "win")
    return {
        "uuid": f"{start}-{end}", "url": f"u/{start}", "time_class": time_class,
        "time_control": "180", "rules": rules, "rated": rated, "end_time": end, "pgn": text,
        "white": {"username": white, "rating": 1500, "result": result},
        "black": {"username": black, "rating": 1520, "result": other},
    }


def test_start_epoch_reads_the_utc_headers():
    assert start_epoch({"UTCDate": "2026.09.02", "UTCTime": "10:00:00"}) == 1788343200
    assert start_epoch({"UTCDate": "2026.09.02"}) is None


def test_think_seconds_skips_the_opening_and_adds_the_increment():
    # White's 5th move (ply 8) took 10 s; earlier plies are book.
    assert think_seconds(PGN, "white", "180") == 10.0
    # Black's 5th move (ply 9) took 20 s, plus a 2 s increment.
    assert think_seconds(PGN, "black", "180+2") == 22.0


def test_parse_game_takes_the_sampled_players_side():
    game = parse_game(raw(white="Them", black="ME", result="win"), "me")
    assert game.colour == "black" and game.result == "loss" and game.opponent == "them"
    assert game.rating == 1520 and game.opponent_rating == 1500


def test_short_or_unrated_or_variant_games_are_not_scorable():
    assert not parse_game(raw(pgn='[UTCDate "2026.09.02"]\n[UTCTime "10:00:00"]\n\n1. e4 e5 1-0'), "me").scorable
    assert not parse_game(raw(rated=False), "me").scorable
    assert not parse_game(raw(rules="chess960"), "me").scorable
    assert not parse_game(raw(time_class="bullet"), "me").scorable
    assert parse_game(raw(time_class="daily"), "me") is None


def game(start, end, result="win", game_id=None):
    return TimelineGame(
        game_id=game_id or str(start), url="", start=start, end=end, time_class="blitz",
        time_control="180", rules="chess", rated=True, colour="white", rating=1500,
        opponent="x", opponent_rating=1500, result=result, result_code=result,
        ply_count=40, scorable=True, think_seconds=3.0,
    )


WINDOW = (0, 10_000_000)
T0 = 100_000


def test_link_builds_sessions_streaks_and_gaps():
    timeline = [
        game(T0, T0 + 300, "loss"),
        game(T0 + 305, T0 + 600, "loss"),
        game(T0 + 640, T0 + 900, "win"),
        game(T0 + 900 + config.SESSION_BREAK_SECONDS, T0 + 4000, "loss"),
    ]
    linked = link(timeline, *WINDOW)
    assert [item.session for item in linked] == [1, 1, 1, 2]
    assert [item.session_rank for item in linked] == [1, 2, 3, 1]
    assert [item.gap_seconds for item in linked] == [None, 5, 40, config.SESSION_BREAK_SECONDS]
    assert [item.previous_result for item in linked] == [None, "loss", "loss", None]
    assert [item.loss_streak for item in linked] == [0, 1, 2, 0]
    assert [item.continued for item in linked] == [True, True, False, False]


def test_window_edges_leave_the_context_unknown():
    linked = link([game(60, 300), game(310, 9_999_000)], 0, 10_000_000)
    assert linked[0].session_rank == 0  # may follow a game played before the window
    assert linked[-1].continued is None  # may be followed by one after it


def test_build_timeline_orders_and_deduplicates():
    games = [raw(start="10:05:00", end=1788343600), raw(start="10:00:00", end=1788343300),
             raw(start="10:00:00", end=1788343300)]
    timeline = build_timeline(games, "me")
    assert [item.start for item in timeline] == [1788343200, 1788343500]
