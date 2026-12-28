"""
Puts the parts together: readings, prediction, alerts, priority and routes.
server.py turns the answers of this class into web pages and JSON.
"""

import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta

import numpy as np

from SmartBin_Web import alerts, impact, live, predictor, registry, router, storage, weather
from SmartBin_Web.config import CO2_KG_PER_KM, FULL_AT, MYT, NEAR_FULL_AT, SERVICE_MINUTES
from SmartBin_Web.priority import colour, score
from SmartBin_Web.registry import areas, bins
from SmartBin_Web.simulator import World
from SmartBin_Web.train import train, weeks

AHEAD = 24                                  # hours shown on the map's time slider
FRESH = 20                                  # seconds before the map is worked out again
VEHICLES = {"compactor": None, "lorry": 5000, "van": 3000}      # loose waste, litres


class Engine:
    def __init__(self, model=None, metrics=None, clock=None):
        self.clock = clock or (lambda: datetime.now(MYT))
        self.model, self.metrics = model, metrics
        self._lock = threading.RLock()
        self._world = self._key = self._history = self._curves = self._map = None
        self._map_at = 0.0
        self._matrix = {}
        self._replay = None

    # ---- data that changes slowly ------------------------------------------------

    def world(self):
        today = self.clock().astimezone(MYT).date()
        with self._lock:
            key = today, registry.version
            if self._world is None or self._key != key:
                self._world, self._key = World(today), key
                self._history = None
            return self._world

    def marked(self):
        """Collections recorded in the website, by simulated bin."""
        out = defaultdict(list)
        for c in storage.collections(since=self.world().t0):
            out[c["bin_id"]].append(c["collected_at"])
        return out

    def forecasts(self):
        """Observed history and predicted waste, renewed at the start of each hour."""
        with self._lock:
            w = self.world()
            hour = int(w.hour(self.clock()))
            if self._history is None or self._history.until != hour:
                self._history = predictor.History(w, hour, self.marked())
                self._curves = self.model.curves(self._history, hour)
            return self._history, self._curves

    def changed(self):
        """Call after a collection or a report so the next map is new."""
        self._map = None

    # ---- the map -------------------------------------------------------------------

    def map(self):
        with self._lock:
            if self._map is None or time.monotonic() - self._map_at > FRESH:
                self._map, self._map_at = self._build_map(), time.monotonic()
            return self._map

    def _build_map(self):
        now = self.clock().astimezone(MYT)
        w = self.world()
        hour = w.hour(now)
        history, curves = self.forecasts()
        marked = self.marked()
        reports = defaultdict(list)
        for r in storage.open_reports():
            reports[r["bin_id"]].append(r)
        rain = weather.rain()

        rows = []
        for b in bins():
            mine = reports[b["id"]]
            row = {**registry.public(b), "reports": mine, "alerts": []}
            if b["source"] == "simulated":
                self._simulated(row, w, hour, history, curves, marked.get(b["id"], ()))
            else:
                self._physical(row, now)
            urgent = sum(r["kind"] in ("overflow", "fire") for r in mine)
            if row["fill"] is None or row["status"] == "offline":
                row.update(score=0, priority="unknown", reasons=[])
            else:
                points, label, reasons = score(b, row["fill"], row["eta_h"], len(mine),
                                               rain.get(b["area"]))
                row.update(score=points, priority=label, reasons=reasons)
            if any(r["kind"] == "fire" for r in mine):
                row["alerts"].append({"code": "fire"})
            if row["status"] == "clean" and urgent >= 2:
                row["alerts"].append({"code": "disagree", "count": urgent, "fill": round(row["fill"])})
            for key in ("eta_h", "early_h", "late_h"):
                hours = row.pop(key)
                row[key[:-2]] = None if hours is None else (now + timedelta(hours=hours)).isoformat()
            rows.append(row)

        places = []
        for a in areas().values():
            count = Counter(r["status"] for r in rows if r["area"] == a["id"])
            places.append({**a, "count": dict(count), "bins": sum(count.values()),
                           "rain": rain.get(a["id"])})
        return {"now": now.isoformat(), "bins": rows, "areas": places,
                "limits": {"near": NEAR_FULL_AT, "full": FULL_AT}}

    def _simulated(self, row, w, hour, history, curves, marked):
        i = w.index[row["id"]]
        off = bool(w.offline[i, int(hour)])
        at = float(int(hour) // 24 * 24) if off else hour       # a dead sensor stops at midnight
        fill = float(w.level(i, at, marked)[0])
        last = w.last_collection(i, hour, marked)
        row.update(fill=round(fill, 1), at=w.when(at).isoformat(), status=colour(fill, not off),
                   collected=last.isoformat() if last else None,
                   curve=None, eta_h=None, early_h=None, late_h=None)
        if off:
            row["alerts"].append({"code": "offline"})
            return
        # The prediction starts at the whole hour; move it to this minute.
        steps = np.arange(predictor.HORIZON) + (hour - int(hour))
        grid = np.arange(predictor.HORIZON + 1)
        rise = np.stack([np.interp(steps, grid, curves[i, :, q]) for q in range(3)])
        rise -= rise[:, :1]
        need = FULL_AT - fill
        row["curve"] = [round(min(100, fill + r)) for r in rise[1, :AHEAD + 1]]
        row["eta_h"] = predictor.hours_until(rise[1], need)
        row["early_h"] = predictor.hours_until(rise[2], need)
        row["late_h"] = predictor.hours_until(rise[0], need)
        jump = alerts.recent_jump(history, i, history.until)
        if jump:
            row["alerts"].append({"code": "jump", "hours": jump[0], "added": round(jump[1]),
                                  "usual": round(jump[2])})

    def _physical(self, row, now):
        s = live.summary(row["id"])
        on = s["kind"] == "live"
        eta = None if s["eta_min"] is None else s["eta_min"] / 60
        done = storage.collections(row["id"])
        row.update(fill=None if s["fill"] is None else round(s["fill"], 1),
                   at=s["at"].isoformat() if s["at"] else None,
                   status=colour(s["fill"], on), message=s["message"],
                   collected=done[-1]["collected_at"].isoformat() if done else None,
                   curve=None, eta_h=eta, early_h=None, late_h=None)
        if on and s["fill"] is not None:
            rate = (s["rate"] or 0) * 60
            row["curve"] = [round(min(100, s["fill"] + rate * h)) for h in range(AHEAD + 1)]
            if s["fill"] >= FULL_AT:
                row["eta_h"] = 0.0
            if done and s["fill"] >= NEAR_FULL_AT and \
                    timedelta(minutes=1) < now - done[-1]["collected_at"] < timedelta(minutes=30):
                row["alerts"].append({"code": "not_emptied", "fill": round(s["fill"])})
        elif s["lid"]:
            row["alerts"].append({"code": "lid"})
        elif s["kind"] != "setup":
            row["alerts"].append({"code": "offline"})

    def bin(self, bin_id):
        return next((r for r in self.map()["bins"] if r["id"] == bin_id), None)

    # ---- one bin -----------------------------------------------------------------

    def history(self, bin_id, days=5):
        """Hourly levels, collections and the 48 h forecast of a simulated bin."""
        w, now = self.world(), self.clock().astimezone(MYT)
        i, hour = w.index[bin_id], w.hour(now)
        marked = self.marked().get(bin_id, ())
        at = np.append(np.arange(int(hour) - days * 24, int(hour) + 1), hour)
        level = w.level(i, at, marked)
        off = w.offline[i, np.minimum(at.astype(int), w.hours - 1)]
        _, curves = self.forecasts()
        ahead = []
        if not off[-1]:
            shift, grid = hour - int(hour), np.arange(predictor.HORIZON + 1)
            for h in range(predictor.HORIZON):
                rise = [np.interp(h + shift, grid, curves[i, :, q]) - np.interp(shift, grid, curves[i, :, q])
                        for q in range(3)]
                ahead.append([(now + timedelta(hours=h)).isoformat(),
                              *[round(min(100, float(level[-1] + r)), 1) for r in rise]])
        return {
            "readings": [[w.when(t).isoformat(), None if o else round(float(v), 1)]
                         for t, v, o in zip(at, level, off)],
            "collections": [w.when(h).isoformat() for h, _ in w.collections(i, marked)
                            if at[0] <= h <= hour],
            "forecast": ahead}

    # ---- what people do ------------------------------------------------------------

    def collect(self, bin_id, username=None, trip_id=None):
        b = self.bin(bin_id)
        new = storage.add_collection(bin_id, b["fill"], username=username, trip_id=trip_id)
        with self._lock:
            self._history = None        # the model must know that the bin is empty now
            self.changed()
        return new

    def undo(self, collection_id):
        done = storage.undo_collection(collection_id)
        with self._lock:
            self._history = None
            self.changed()
        return done

    # ---- routes ----------------------------------------------------------------------

    def _area_matrix(self, start, members):
        """Road distances between the start and every bin of an area, kept for a while."""
        points = [start] + [(b["lat"], b["lon"]) for b in members]
        key = tuple((round(a, 4), round(b, 4)) for a, b in points)
        saved = self._matrix.get(key)
        if saved is None or (not saved[2] and time.monotonic() - saved[3] > 60):
            saved = (*router.road_matrix(points), time.monotonic())
            if len(self._matrix) > 50:
                self._matrix.clear()
            self._matrix[key] = saved
        return points, saved[0], saved[1], saved[2]

    def route(self, area, start=None, pick="soon", hours=6, vehicle="compactor", back=True, only=None):
        """
        Plan one trip in an area.
        pick: "full" = red bins, "soon" = red bins and bins predicted to be full
        within `hours`, "all" = every bin, "chosen" = the ids in `only`.
        """
        place, now = areas()[area], self.clock().astimezone(MYT)
        members = [b for b in self.map()["bins"] if b["area"] == area]
        limit = now + timedelta(hours=hours)

        def wanted(b):
            if pick == "chosen":
                return b["id"] in (only or ())
            if pick == "all":
                return True
            if b["status"] == "offline":
                return False
            if b["status"] == "full" or b["priority"] == "high" and len(b["reports"]) >= 2:
                return True
            return pick == "soon" and b["eta"] is not None and datetime.fromisoformat(b["eta"]) <= limit

        chosen = sorted((k for k, b in enumerate(members) if wanted(b)),
                        key=lambda k: -members[k]["score"])
        room, take, left = VEHICLES[vehicle], [], []
        for k in chosen:                            # most urgent first until the truck is full
            litres = members[k]["litres"] * (members[k]["fill"] or 0) / 100
            if room is not None and litres > room:
                left.append(members[k]["id"])
                continue
            room = None if room is None else room - litres
            take.append(k)

        begin = tuple(start) if start else (place["lat"], place["lon"])
        points, km, minutes, real = self._area_matrix(begin, members)
        plan = router.solve(km, minutes, [k + 1 for k in take], back, by_time=real)
        everything = router.solve(km, minutes, range(1, len(points)), back, by_time=real)

        clock, stops = 0.0, []
        for k, leg in zip(plan["order"], plan["legs"]):
            clock += leg["minutes"]
            b = members[k - 1]
            stops.append({"id": b["id"], "km": round(leg["km"], 2), "minutes": round(leg["minutes"], 1),
                          "arrive": (now + timedelta(minutes=clock)).isoformat()})
            clock += SERVICE_MINUTES
        line = None
        if stops:
            path = [points[0]] + [points[k] for k in plan["order"]] + ([points[0]] if back else [])
            line = (router.road_line(path) if real else None) or [list(p) for p in path]
        return {
            "area": area, "start": list(begin), "own_start": bool(start), "back": back, "stops": stops,
            "left": left, "line": line, "real_roads": real, "km": round(plan["km"], 2),
            "minutes": round(plan["minutes"] + SERVICE_MINUTES * len(stops)),
            "litres": round(sum(members[k]["litres"] * (members[k]["fill"] or 0) / 100 for k in take)),
            "all": {"stops": len(members), "km": round(everything["km"], 2),
                    "minutes": round(everything["minutes"] + SERVICE_MINUTES * len(members))},
            "co2_saved": round(max(0, everything["km"] - plan["km"]) * CO2_KG_PER_KM, 1)}

    # ---- planning page -------------------------------------------------------------

    def analysis(self, area=None, days=28):
        """Patterns, advice for every bin, open problems and model quality."""
        w, now = self.world(), self.clock().astimezone(MYT)
        history, _ = self.forecasts()
        rows = [r for r in self.map()["bins"] if area in (None, "", r["area"])]
        sim = [r for r in rows if r["source"] == "simulated"]
        idx = np.array([w.index[r["id"]] for r in sim], int)
        end = history.until // 24 * 24                  # whole days only
        start = end - days * 24
        added = np.diff(history.sum[idx, start:end + 1], axis=1)
        by_day = added.reshape(len(idx), days, 24)
        dow = w.dow_of[start:end:24]
        heat = [[round(float(by_day[:, dow == d, h].mean()), 2) for h in range(24)] for d in range(7)]

        marked = self.marked()
        advice = []
        for k, r in enumerate(sim):
            i = w.index[r["id"]]
            level = w.level(i, np.arange(start, end), marked.get(r["id"], ()))
            visits = [h for h, _ in w.collections(i, marked.get(r["id"], ())) if start < h < end]
            at_visit = w.level(i, np.array(visits) - 0.01, marked.get(r["id"], ())) if visits else []
            daily = by_day[k].sum(axis=1)
            busy = float(np.quantile(daily, 0.9))
            advice.append({
                "id": r["id"], "name": r["name"], "area": r["area"], "type": r["type"],
                "daily": round(float(daily.mean())), "busy": round(busy),
                "full_hours": round(float((level >= FULL_AT).mean() * 24), 1),
                "at_visit": round(float(np.mean(at_visit))) if visits else None,
                "early": int(sum(v < 40 for v in at_visit)),
                "late": int(sum(v >= FULL_AT for v in at_visit)), "visits": len(visits),
                "advice": "two_days" if busy <= 42 else "daily" if busy <= 85
                          else "twice" if busy <= 170 else "bigger"})
        advice.sort(key=lambda a: -a["daily"])

        soon = now + timedelta(hours=6)
        return {
            "now": now.isoformat(), "days": days,
            "tiles": {
                "bins": len(rows),
                "full": sum(r["status"] == "full" for r in rows),
                "soon": sum(r["status"] in ("near", "clean") and r["eta"] is not None
                            and datetime.fromisoformat(r["eta"]) <= soon for r in rows),
                "problems": sum(len(r["alerts"]) for r in rows),
                "reports": sum(len(r["reports"]) for r in rows)},
            "heat": heat, "advice": advice, "findings": self._findings(heat, advice, by_day, dow, area),
            "problems": [{"id": r["id"], "name": r["name"], "area": r["area"], "alerts": r["alerts"],
                          "reports": r["reports"]} for r in rows if r["alerts"] or r["reports"]],
            "model": self.metrics}

    def timetable(self, hours):
        """Replay the test weeks with other round times (see impact.py)."""
        with self._lock:
            if self._replay is None:
                day = datetime.fromisoformat(self.metrics["test_to"]).date()
                w = World(day, bins=registry.original())
                self._replay = w, predictor.History(w, weeks(w)[1]), {}
            w, history, cache = self._replay
            return impact.try_rounds(w, history, self.model, *weeks(w), hours, cache)

    def records(self, area=None, days=30):
        """Collections marked by people, totals, and the trips behind them."""
        now = self.clock().astimezone(MYT)
        since = now - timedelta(days=days)
        names = {b["id"]: b for b in bins()}
        rows = []
        for c in reversed(storage.collections(since=since)):
            b = names.get(c["bin_id"])
            if area and (b is None or b["area"] != area):
                continue
            rows.append({"id": c["id"], "at": c["collected_at"].isoformat(), "bin": c["bin_id"],
                         "name": b["name"] if b else "Removed bin", "area": b["area"] if b else None,
                         "fill": c["fill_before"], "by": c["username"], "trip": c["trip_id"],
                         "real": bool(b) and b["source"] == "thingspeak"})
        trips = [t for t in storage.trips(since) if area in (None, "", t["area"])]
        # a trip that was stopped early counts for the part that was driven
        part = [min(1, t["emptied"] / t["stops"]) for t in trips]
        driven = sum(t["km"] * p for t, p in zip(trips, part))
        saved = sum(max(0, t["all_km"] - t["km"]) * p for t, p in zip(trips, part))
        levels = [r["fill"] for r in rows if r["fill"] is not None]
        by_day = Counter(datetime.fromisoformat(r["at"]).astimezone(MYT).date() for r in rows)
        span = min(days, 30)
        return {
            "rows": rows, "trips": trips,
            "per_day": [[(now.date() - timedelta(days=d)).isoformat(), by_day[now.date() - timedelta(days=d)]]
                        for d in range(span - 1, -1, -1)],
            "totals": {"emptied": len(rows), "trips": len(trips),
                       "level": round(float(np.mean(levels))) if levels else None,
                       "early": sum(v < 40 for v in levels),
                       "km": round(driven, 1), "km_saved": round(saved, 1),
                       "co2_saved": round(saved * CO2_KG_PER_KM, 1)}}

    @staticmethod
    def _findings(heat, advice, by_day, dow, area):
        """Three or four sentences a manager can act on, written from the numbers."""
        if not advice:
            return []
        names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        heat, out = np.array(heat), []
        hours = heat.mean(axis=0)
        at = int(np.argmax([sum(np.roll(hours, -h)[:3]) for h in range(24)]))
        share = sum(np.roll(hours, -at)[:3]) / hours.sum()
        out.append(f"The busiest three hours are {at:02d}:00 to {(at + 3) % 24:02d}:00. "
                   f"They bring {share:.0%} of a day's waste.")
        week = heat.sum(axis=1)
        top = int(np.argmax(week))
        rest = (week[5:].mean() / week[:5].mean() - 1)
        out.append(f"{names[top]} is the heaviest day. Weekends bring "
                   f"{abs(rest):.0%} {'more' if rest > 0 else 'less'} waste than weekdays.")
        visits = max(1, sum(a["visits"] for a in advice))
        early, late = sum(a["early"] for a in advice), sum(a["late"] for a in advice)
        if early / visits >= 0.05:
            out.append(f"{early} of {visits} fixed-round visits ({early / visits:.0%}) emptied a bin that "
                       "was less than 40% full. These trips could be skipped.")
        if late / visits >= 0.05:
            out.append(f"At {late} of {visits} fixed-round visits ({late / visits:.0%}) the bin was already "
                       "full. The crew came too late.")
        worst = max(advice, key=lambda a: a["full_hours"])
        if worst["full_hours"] >= 1:
            where = "" if area else f" ({areas()[worst['area']]['name']})"
            out.append(f"{worst['name']}{where} is full for {worst['full_hours']} hours on an average day, "
                       "longer than any other bin here.")
        return out


def start(progress=print, clock=None):
    """Load the trained model, or train it on the first start."""
    model, metrics = predictor.load()
    if model is not None and "best_rounds" not in metrics:      # trained by an older version
        model = None
    if model is None:
        progress("First start: training the prediction model. This takes about half a minute.")
        model, metrics = train(progress=progress)
    return Engine(model, metrics, clock)
