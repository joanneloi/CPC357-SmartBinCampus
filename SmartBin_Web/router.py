"""
Collection route: which order visits the chosen bins with the least driving?

Road distances come from OSRM (OpenStreetMap roads, one-way streets included).
When it cannot be reached, straight-line distance times ROAD_FACTOR is used and
the website says the route is an estimate.

Ordering: nearest neighbour from every possible first stop, each improved with
2-opt and or-opt until nothing gets better; the shortest result wins. The road matrix is not symmetric because of one-way streets,
so every change is judged on the length of the whole route.
"""

import logging
from math import asin, cos, radians, sin, sqrt

import numpy as np
import requests

from SmartBin_Web.config import CITY_SPEED_KMH, OSRM_URL, ROAD_FACTOR

log = logging.getLogger(__name__)
TIMEOUT = 6


def straight_km(a, b):
    """Great-circle distance between two (lat, lon) points."""
    la1, lo1, la2, lo2 = map(radians, (*a, *b))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def estimated_matrix(points):
    km = np.array([[straight_km(a, b) * ROAD_FACTOR for b in points] for a in points])
    return km, km / CITY_SPEED_KMH * 60


def _osrm(service, points, **params):
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    r = requests.get(f"{OSRM_URL}/{service}/v1/driving/{path}", params=params, timeout=TIMEOUT,
                     headers={"User-Agent": "SmartBinMalaysia/1.0 (USM CPC357 student project)"})
    r.raise_for_status()
    body = r.json()
    if body.get("code") != "Ok":
        raise ValueError(body.get("code"))
    return body


def road_matrix(points):
    """Return (km, minutes, True) from OSRM, or an estimate and False."""
    try:
        body = _osrm("table", points, annotations="duration,distance")
        km = np.array(body["distances"], float) / 1000
        minutes = np.array(body["durations"], float) / 60
        if np.isfinite(km).all() and np.isfinite(minutes).all():
            return km, minutes, True
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        log.warning("Road service not used: %s", type(e).__name__)
    return (*estimated_matrix(points), False)


def road_line(points):
    """The driven line as [[lat, lon], ...], or None."""
    try:
        body = _osrm("route", points, overview="full", geometries="geojson")
        return [[lat, lon] for lon, lat in body["routes"][0]["geometry"]["coordinates"]]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return None


def length(order, d, back):
    """Total cost of a route that starts at 0; back adds the way home."""
    total = sum(d[a][b] for a, b in zip([0] + order[:-1], order))
    return total + (d[order[-1]][0] if back and order else 0)


def improve(order, d, back):
    """2-opt and or-opt: change the order while the whole route gets shorter."""
    best, improved, n = length(order, d, back), True, len(order)
    while improved:
        improved = False
        options = [order[:i] + order[i:j + 1][::-1] + order[j + 1:]     # turn a part around
                   for i in range(n - 1) for j in range(i + 1, n)]
        for size in (1, 2, 3):                                          # move a short part
            for i in range(n - size + 1):
                part, rest = order[i:i + size], order[:i] + order[i + size:]
                options += [rest[:k] + part + rest[k:] for k in range(len(rest) + 1) if k != i]
        for option in options:
            cost = length(option, d, back)
            if cost < best - 1e-9:
                order, best, improved = option, cost, True
    return order, best


def best_order(d, back=False):
    """Order of stops 1..n-1 with a short total cost, trying every first stop."""
    d = np.asarray(d, float).tolist()                   # plain lists are faster here
    stops = range(1, len(d))
    best = ([], 0.0 if len(d) < 2 else float("inf"))
    for first in stops:
        order, left = [first], set(stops) - {first}
        while left:                                     # nearest neighbour
            order.append(min(left, key=d[order[-1]].__getitem__))
            left.remove(order[-1])
        best = min(best, improve(order, d, back), key=lambda r: r[1])
    return best[0]


def solve(km, minutes, stops, back=True, by_time=False):
    """
    Best route from point 0 through the chosen stops (indexes in the matrices).
    Returns the stops in order with the length of every leg.
    """
    keep = [0] + list(stops)
    cost = (minutes if by_time else km)[np.ix_(keep, keep)]
    order = [keep[i] for i in best_order(cost, back)]
    path = [0] + order + ([0] if back and order else [])
    legs = [{"km": float(km[a, b]), "minutes": float(minutes[a, b])} for a, b in zip(path, path[1:])]
    return {"order": order, "legs": legs,
            "km": sum(g["km"] for g in legs), "minutes": sum(g["minutes"] for g in legs)}
