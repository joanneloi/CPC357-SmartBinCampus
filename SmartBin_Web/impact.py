"""
Would the prediction help a city? A replay of the same three weeks of waste
under four ways of working. All numbers are simulated, and say so on screen.

  fixed      every bin once a day at 07:00, full or not
  fixed2     every bin twice a day at 07:00 and 19:00
  threshold  rounds at 07:00 and 19:00, only bins that are 80% full
  smart      the same two rounds, only bins that the model expects to pass
             90% before the next round

The weeks are the test weeks: the model was trained on earlier weeks only.

try_rounds() answers a manager's question: what if the rounds were at other
times? best_times() looks for the best ones. It chooses them on the two weeks
before the test weeks, so the result on the test weeks is a fair one.
"""

from itertools import combinations

import numpy as np

from SmartBin_Web.config import CO2_KG_PER_KM, FULL_AT
from SmartBin_Web.registry import known_areas
from SmartBin_Web.router import estimated_matrix, solve

ROUNDS = (7, 19)
THRESHOLD = 80


def replay(world, start, end, choose, hours):
    """Run one policy. choose(hour, levels) returns the bins to visit."""
    level = world.level_start(start)
    over, visits, seen, rounds = 0, 0, [], []
    for h in range(start, end):
        if world.hour_of[h] in hours:
            go = choose(h, level)
            if len(go):
                seen += list(level[go])
                visits += len(go)
                rounds.append(go)
                level[go] = 0
        level = np.minimum(100, level + world.added[:, h])
        over += int((level >= FULL_AT).sum())
    return {"over": over, "visits": visits, "fill": float(np.mean(seen)), "rounds": rounds}


def distance(world, rounds):
    """Kilometres driven: one route per area and round, starting in the area centre."""
    info, cache, total = known_areas(), {}, 0.0
    for go in rounds:
        by_area = {}
        for i in go:
            by_area.setdefault(world.bins[i]["area"], []).append(int(i))
        for area, members in by_area.items():
            key = (area, tuple(members))
            if key not in cache:
                points = [(info[area]["lat"], info[area]["lon"])]
                points += [(world.bins[i]["lat"], world.bins[i]["lon"]) for i in members]
                cache[key] = solve(*estimated_matrix(points), range(1, len(points)))["km"]
            total += cache[key]
    return total


def expected(world, history, model, start, end, hour, gap):
    """Predicted extra waste between a round at `hour` and the next one, for every day."""
    return {h: model.curves(history, h, steps=(gap,))[:, 1, 1]
            for h in range(start, end) if world.hour_of[h] == hour}


def smart(world, history, model, start, end, hours, cache=None):
    """The replay with prediction for any set of round times."""
    hours, ahead, cache = sorted(hours), {}, {} if cache is None else cache
    for k, hour in enumerate(hours):
        gap = (hours[(k + 1) % len(hours)] - hour) % 24 or 24
        key = start, end, hour, gap
        if key not in cache:
            cache[key] = expected(world, history, model, start, end, hour, gap)
        ahead.update(cache[key])
    return replay(world, start, end, lambda h, level: np.flatnonzero(level + ahead[h] >= FULL_AT), hours)


def result(world, r):
    km = distance(world, r["rounds"])
    return {"overflow_hours": r["over"], "visits": r["visits"], "km": round(km),
            "fill_when_collected": round(r["fill"], 1), "co2_kg": round(km * CO2_KG_PER_KM)}


def whole_days(world, start, end):
    start += (ROUNDS[0] - world.hour_of[start]) % 24        # begin at 07:00
    return start, start + (end - start) // 24 * 24


def compare(world, history, model, start, end):
    start, end = whole_days(world, start, end)
    everything = np.arange(len(world.bins))
    out = {"days": int((end - start) // 24), "bins": len(world.bins), "policies": {}}
    for name, hours, choose in (
            ("fixed", ROUNDS[:1], lambda h, level: everything),
            ("fixed2", ROUNDS, lambda h, level: everything),
            ("threshold", ROUNDS, lambda h, level: np.flatnonzero(level >= THRESHOLD))):
        out["policies"][name] = result(world, replay(world, start, end, choose, hours))
    out["policies"]["smart"] = result(world, smart(world, history, model, start, end, ROUNDS))
    return out


def try_rounds(world, history, model, start, end, hours, cache=None):
    """Prediction against visiting every bin, both at the same round times."""
    start, end = whole_days(world, start, end)
    everything = np.arange(len(world.bins))
    return {"hours": sorted(hours), "days": int((end - start) // 24),
            "smart": result(world, smart(world, history, model, start, end, hours, cache)),
            "fixed": result(world, replay(world, start, end, lambda h, level: everything, hours))}


def best_times(world, history, model, start, end, rounds, every=2, cache=None):
    """The round times (1 or 2 a day) with the fewest hours full on these weeks."""
    start, end = whole_days(world, start, end)
    cache = {} if cache is None else cache
    options = [t for t in combinations(range(0, 24, every), rounds)
               if rounds == 1 or 6 <= t[1] - t[0] <= 18]        # at least 6 hours apart
    return list(min(options, key=lambda t: smart(world, history, model, start, end, t, cache)["over"]))
