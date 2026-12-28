"""Simulated history, the learned model and dumping alerts."""

import numpy as np

from SmartBin_Web import predictor
from SmartBin_Web.simulator import World


def test_history_is_repeatable(world):
    again = World(world.today)
    assert np.array_equal(world.added, again.added) and world.rounds == again.rounds


def test_levels_stay_in_range_and_drop_after_a_collection(world):
    hours = np.arange(0, 24 * 100)
    for i in range(0, len(world.bins), 9):
        level = world.level(i, hours)
        assert level.min() >= 0 and level.max() <= 100
    at = 24 * 60 + 10
    before, after = world.level(3, [at + 5])[0], world.level(3, [at + 5], [world.when(at + 5)])[0]
    assert after <= before and after < 1


def test_model_does_not_see_the_future(world):
    """Changing what happens after hour t must not change the prediction at t."""
    t = predictor.WARM_UP + 500
    b, h = np.arange(20), np.full(20, 24)
    x = predictor.History(world, t).features(b, np.full(20, t), h)
    y = predictor.History(world, t + 200).features(b, np.full(20, t), h)
    assert np.allclose(x[:, :8], y[:, :8]) and np.allclose(x[:, 8:], y[:, 8:], rtol=0.2, atol=3)


def test_model_beats_the_simple_methods(trained):
    m = trained[1]
    assert m["mae"]["model"] < m["mae"]["average"] < m["mae"]["linear"]
    assert m["eta_error_hours"]["model"]["mean"] < m["eta_error_hours"]["linear"]["mean"]
    assert 0.72 <= m["window_coverage"] <= 0.90


def test_dumping_alerts(trained):
    d = trained[1]["dumping"]
    assert d["precision"] >= 0.6 and d["recall"] >= 0.6


def test_curves_rise_and_keep_their_order(trained, world):
    t = 24 * 110
    c = trained[0].curves(predictor.History(world, t), t)
    assert (np.diff(c, axis=1) >= -1e-9).all() and (np.diff(c, axis=2) >= -1e-9).all()


def test_hours_until():
    assert predictor.hours_until(np.array([0, 10, 30]), 20) == 1.5
    assert predictor.hours_until(np.array([0, 10, 30]), 31) is None
    assert predictor.hours_until(np.array([0, 10, 30]), -2) == 0


def test_prediction_saves_overflow_in_the_replay(trained):
    p = trained[1]["impact"]["policies"]
    assert p["smart"]["overflow_hours"] < p["fixed"]["overflow_hours"] / 2
    assert p["smart"]["visits"] < p["fixed2"]["visits"] * 0.7
