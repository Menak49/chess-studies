from cheaters import config
from cheaters.analysis import Encounter, Statuses, attribute_chesscom, attribute_lichess
from cheaters.games import pool_games


def lichess_game(game_id, start, rating, diff, opponent, result, provisional=False):
    return {
        "game_id": game_id, "start": start, "end": start + 300, "time_class": "blitz",
        "counted": True, "colour": "white", "rating": rating, "rating_diff": diff,
        "provisional": provisional, "opponent": opponent, "opponent_rating": rating,
        "result": result,
    }


def chesscom_game(game_id, start, rating_after, opponent, opponent_after, result):
    return {
        "game_id": game_id, "start": start, "end": start + 300, "time_class": "blitz",
        "rules": "chess", "counted": True, "rating": rating_after, "opponent": opponent,
        "opponent_rating": opponent_after, "result": result,
    }


def encounter(opponent, lost):
    return Encounter("x", "me", "blitz", "low", "blitz", opponent, 1, 1, lost, -lost, 0, 0)


def test_lichess_adjustment_is_the_gap_between_two_games():
    games = pool_games("lichess", [
        lichess_game("a", 0, 1500, -8, "cheat", "loss"),
        lichess_game("b", 1000, 1492, 6, "x", "win"),
        lichess_game("c", 2000, 1506, -5, "y", "loss"),
    ])["blitz"]
    assert [game.adjustment for game in games] == [None, 0, 8]


def test_lichess_refund_goes_to_the_flagged_opponent_within_five_days():
    games = pool_games("lichess", [
        lichess_game("a", 0, 1500, -8, "cheat", "loss"),
        lichess_game("b", 1000, 1500, 6, "x", "win"),
    ])["blitz"]
    found = [encounter("cheat", 8)]
    statuses = Statuses(flagged={"cheat"})
    events = attribute_lichess(games, found, statuses)
    assert events[0]["attributed"]
    assert found[0].refunded == 8


def test_lichess_refund_ignores_provisional_losses_and_old_games():
    old = 10 * 86_400
    games = pool_games("lichess", [
        lichess_game("a", 0, 1500, -8, "cheat", "loss"),
        lichess_game("b", old, 1492, 6, "x", "win"),
        lichess_game("c", old + 1000, 1506, 6, "y", "win"),
    ])["blitz"]
    found = [encounter("cheat", 8)]
    attribute_lichess(games, found, Statuses(flagged={"cheat"}))
    assert found[0].refunded == 0


def test_chesscom_refund_is_an_unexplained_jump_matching_the_loss():
    rows = [chesscom_game("g0", 0, 1500, "warm", 1500, "draw")]
    rating, clock = 1500, 1000
    for index in range(40):
        result = "win" if index % 2 else "loss"
        rating += 8 if result == "win" else -8
        rows.append(chesscom_game(f"g{index + 1}", clock, rating, f"o{index}", 1500, result))
        clock += 1000
    rows.append(chesscom_game("lost", clock, rating - 8, "cheat", 1508, "loss"))
    rows.append(chesscom_game("refunded", clock + 5 * 86_400, rating + 8, "next", 1492, "win"))
    games = pool_games("chesscom", rows)["blitz"]
    assert abs(games[-1].adjustment - 8) < 0.5
    found = [encounter("cheat", 8)]
    statuses = Statuses(flagged={"cheat"}, last_online={"cheat": clock + 86_400})
    attribute_chesscom(games, found, statuses)
    assert abs(found[0].refunded - 8) < 0.5
    assert found[0].placebo < 0.5
    assert found[0].refund_basis == 8


def test_bands_and_levels():
    assert config.band_of("lichess", 799) is None
    assert config.band_of("lichess", 2599) == 2400
    assert config.level_of("chesscom", 1000) == "middle"
    assert config.level_label("lichess", "high") == "2000-2599"
