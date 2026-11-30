import numpy as np
import pandas as pd

from tilt import profiles


def noisy_effects(tau: float, players: int = 2000, seed: int = 3) -> pd.DataFrame:
    """Per-player estimates: a true effect drawn with spread `tau`, plus noise."""
    rng = np.random.default_rng(seed)
    errors = rng.uniform(0.02, 0.06, players)
    truth = rng.normal(-0.01, tau, players)
    return pd.DataFrame({
        "username": [f"p{index}" for index in range(players)],
        "estimate": truth + rng.normal(0, errors),
        "std_error": errors,
        "games": rng.integers(100, 1000, players),
    })


def test_spread_recovers_the_true_spread_and_finds_none_when_absent():
    reading = profiles.spread(noisy_effects(0.02))
    assert abs(reading.tau - 0.02) < 0.005
    assert abs(reading.mean + 0.01) < 0.003
    assert reading.p_value < 0.001
    flat = profiles.spread(noisy_effects(0.0))
    assert flat.tau < 0.008 and flat.p_value > 0.01


def test_shrinking_pulls_noisy_estimates_harder():
    effects = noisy_effects(0.02)
    shrunk = profiles.shrink(effects, profiles.spread(effects))
    assert shrunk["reliability"].between(0, 1).all()
    noisy = shrunk["std_error"] > 0.05
    assert shrunk.loc[noisy, "reliability"].mean() < shrunk.loc[~noisy, "reliability"].mean()
    distance = (shrunk["shrunk"] - shrunk["estimate"]).abs()
    assert distance[noisy].mean() > distance[~noisy].mean()


def test_third_means_are_symmetric_around_the_mean():
    reading = profiles.Spread(500, -0.01, 0.001, 0.02, 600.0, 0.01)
    most, least = reading.third_means()
    assert most < -0.01 < least
    assert abs((most + least) / 2 + 0.01) < 1e-12
    assert abs(reading.share_negative - 0.6915) < 0.001


def test_place_reads_an_outside_player_against_the_spread():
    row = pd.Series({"mean": -0.01, "tau": 0.02})
    strong = profiles.place(-0.08, 0.01, row)
    weak = profiles.place(0.02, 0.01, row)
    assert strong["p_negative"] > 0.99 and strong["percentile"] > 0.9
    assert weak["percentile"] < 0.2


def test_correlation_counts_the_units_it_is_given():
    rng = np.random.default_rng(5)
    first = pd.Series(rng.normal(size=400))
    second = first * 0.3 + pd.Series(rng.normal(size=400))
    wide = profiles.correlation(first, second, count=100)
    narrow = profiles.correlation(first, second)
    assert wide["correlation"] == narrow["correlation"]
    assert wide["ci_high"] - wide["ci_low"] > narrow["ci_high"] - narrow["ci_low"]
