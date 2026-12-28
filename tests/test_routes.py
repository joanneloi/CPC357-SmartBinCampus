"""Route order on real road distances, and the choices of the collector."""

import json
from itertools import permutations
from pathlib import Path

import numpy as np
import pytest

from SmartBin_Web import router

ROADS = json.loads((Path(__file__).parent / "osrm_george_town.json").read_text())
KM = np.array(ROADS["distances"]) / 1000
MINUTES = np.array(ROADS["durations"]) / 60


@pytest.mark.parametrize("back", [True, False])
def test_order_matches_brute_force(back):
    rng = np.random.default_rng(7)
    for _ in range(15):
        stops = [int(k) for k in rng.choice(np.arange(1, 13), 6, replace=False)]
        found = router.solve(KM, MINUTES, stops, back, by_time=True)
        best = min(router.length(list(p), MINUTES, back) for p in permutations(stops))
        assert sorted(found["order"]) == sorted(stops)
        assert found["minutes"] <= best * 1.02


def test_empty_and_single_routes():
    assert router.solve(KM, MINUTES, [])["km"] == 0
    assert router.solve(KM, MINUTES, [4], back=False)["order"] == [4]


def test_estimate_is_used_when_the_road_service_fails():
    km, minutes, real = router.road_matrix([(5.4127, 100.3398), (5.4150, 100.3373)])
    assert not real and km[0, 1] == pytest.approx(0.75, abs=0.05) and minutes[0, 1] > 0


def test_road_service_answer_is_understood(monkeypatch):
    class Answer:
        def raise_for_status(self): pass
        def json(self): return ROADS
    asked = []
    monkeypatch.setattr(router.requests, "get", lambda url, **k: asked.append(url) or Answer())
    km, _, real = router.road_matrix([(5.4183, 100.3309)] * 13)
    assert real and km.shape == (13, 13)
    assert "100.330900,5.418300" in asked[0]            # OSRM wants longitude first


def test_picks(engine):
    bins = [b for b in engine.map()["bins"] if b["area"] == "george-town"]
    red = {b["id"] for b in bins if b["status"] == "full"}
    ids = {k: {s["id"] for s in engine.route("george-town", pick=k)["stops"]} for k in ("full", "soon", "all")}
    assert ids["full"] == red and red <= ids["soon"] <= ids["all"] and len(ids["all"]) == 12
    chosen = engine.route("george-town", pick="chosen", only=["BIN004", "BIN015"])
    assert {s["id"] for s in chosen["stops"]} == {"BIN004", "BIN015"}


def test_small_van_takes_the_most_urgent_bins(engine):
    r = engine.route("george-town", pick="all", vehicle="van")
    assert r["litres"] <= 3000 and r["left"]
    score = {b["id"]: b["score"] for b in engine.map()["bins"]}
    assert max(score[s["id"]] for s in r["stops"]) == max(score[i] for i in score
                                                          if i in {*r["left"], *(s["id"] for s in r["stops"])})
