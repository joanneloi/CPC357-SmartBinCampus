"""
Simulated bins.

Only BIN001 has real hardware. This module gives the other bins a realistic,
repeatable fill history so the map, the AI model and the router can be shown
at city scale. The website labels every one of these bins as simulated.

What is modelled: a daily pattern for each kind of place, weekends, public
holidays in each state, night-market days, week-to-week drift, random noise,
missed rounds, sudden dumping and sensors that go offline.

The random numbers depend only on the bin and the date, so every restart, and
every laptop, shows the same history.
"""

from datetime import datetime, timedelta

import holidays
import numpy as np

from SmartBin_Web.config import MYT
from SmartBin_Web.registry import STATES, known_areas, simulated

DAYS_BACK = 120
DAYS_AHEAD = 4

# (average fill per day %, weekend multiplier, holiday multiplier, hourly weights)
PLACES = {
    "food":         (66, 1.30, 1.35, [1, 0, 0, 0, 0, 1, 3, 6, 6, 4, 3, 5, 9, 9, 5, 3, 3, 5, 8, 10, 10, 8, 5, 2]),
    "market":       (74, 1.35, 0.90, [0, 0, 0, 1, 3, 7, 11, 13, 13, 12, 10, 8, 6, 4, 2, 1, 1, 1, 1, 0, 0, 0, 0, 0]),
    "night_market": (36, 1.30, 1.40, [4, 1, 0, 0, 0, 0, 0, 0, 1, 1, 1, 2, 2, 2, 1, 1, 2, 5, 11, 15, 17, 15, 11, 7]),
    "mall":         (54, 1.50, 1.35, [0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 5, 8, 11, 11, 9, 8, 8, 9, 10, 10, 9, 5, 1, 0]),
    "transit":      (62, 0.85, 1.20, [1, 0, 0, 0, 0, 3, 8, 12, 11, 6, 4, 4, 5, 5, 4, 5, 6, 10, 12, 9, 6, 4, 3, 2]),
    "campus":       (46, 0.30, 0.12, [0, 0, 0, 0, 0, 0, 0, 2, 8, 11, 11, 10, 11, 10, 10, 9, 7, 4, 2, 2, 1, 1, 0, 0]),
    "park":         (33, 1.90, 1.80, [0, 0, 0, 0, 0, 1, 6, 10, 9, 6, 4, 3, 3, 2, 2, 3, 7, 12, 13, 9, 5, 3, 2, 0]),
    "tourist":      (43, 1.45, 1.65, [0, 0, 0, 0, 0, 0, 0, 1, 3, 6, 9, 11, 11, 10, 9, 9, 9, 8, 6, 4, 2, 1, 1, 0]),
    "hospital":     (54, 0.88, 0.85, [2, 1, 1, 1, 1, 2, 4, 7, 8, 8, 8, 8, 9, 8, 7, 6, 6, 5, 4, 4, 3, 3, 2, 2]),
}
SEED = 376
DUMP_CHANCE = 0.012         # chance per bin per day of sudden dumping
OFFLINE_CHANCE = 0.012      # chance per bin per day of a dead sensor
MISSED_ROUND = 0.06


class World:
    """Hourly history for every simulated bin around one date."""

    def __init__(self, today, days_back=DAYS_BACK, days_ahead=DAYS_AHEAD, bins=None):
        self.today = today
        self.bins = simulated() if bins is None else bins
        self.index = {b["id"]: i for i, b in enumerate(self.bins)}
        first = today - timedelta(days=days_back)
        self.t0 = datetime(first.year, first.month, first.day, tzinfo=MYT)
        days = days_back + days_ahead
        self.hours = days * 24
        dates = [first + timedelta(days=d) for d in range(days)]
        self.hour_of = np.tile(np.arange(24), days)
        self.dow_of = np.repeat([d.weekday() for d in dates], 24)

        years = sorted({d.year for d in dates})
        calendar = {}
        for code in STATES.values():
            days_off = holidays.country_holidays("MY", subdiv=code, years=years)
            calendar[code] = np.repeat([d in days_off for d in dates], 24)
        place = known_areas()
        self.holiday_of = np.array([calendar[place[b["area"]]["holiday_code"]] for b in self.bins])

        self.added = np.zeros((len(self.bins), self.hours))     # waste added per hour, %
        self.dumps = np.zeros_like(self.added, dtype=bool)
        self.offline = np.zeros_like(self.added, dtype=bool)
        self.rounds = []                                        # per bin: [(hour, left behind)]
        for i, b in enumerate(self.bins):
            self._fill_bin(i, b, dates)
        self.total = np.concatenate(
            [np.zeros((len(self.bins), 1)), np.cumsum(self.added, axis=1)], axis=1)

    def _fill_bin(self, i, b, dates):
        number = int(b["id"][3:])
        fixed = np.random.default_rng([SEED, number])
        base, weekend, holiday, weights = PLACES[b["type"]]
        shape = np.array(weights, float) / sum(weights)
        base *= fixed.lognormal(0, 0.22)
        nights = set(fixed.choice(7, size=int(fixed.integers(2, 6)), replace=False)) | {5}
        every = int(np.clip(round(74 / base), 1, 3))            # days between crew visits
        offset = int(fixed.integers(0, every))
        visit = int(fixed.choice([22, 23, 6] if b["type"] == "market" else [6, 7, 8, 9]))
        rounds = []
        for d, day in enumerate(dates):
            rng = np.random.default_rng([SEED, number, day.toordinal()])
            week = np.random.default_rng([SEED, number, day.toordinal() // 7, 7])
            level = base * week.lognormal(0, 0.12) * rng.lognormal(0, 0.14)
            if day.weekday() >= 5:
                level *= weekend
            if self.holiday_of[i, d * 24]:
                level *= holiday
            if b["type"] == "night_market" and day.weekday() in nights:
                level *= 2.1
            hourly = level * shape * rng.lognormal(0, 0.30, 24)
            if rng.random() < DUMP_CHANCE:
                h = int(rng.integers(8, 23))
                hourly[h] += rng.uniform(25, 50)
                self.dumps[i, d * 24 + h] = True
            if rng.random() < OFFLINE_CHANCE:
                self.offline[i, d * 24:(d + 1) * 24] = True
            self.added[i, d * 24:(d + 1) * 24] = hourly
            if (day.toordinal() + offset) % every == 0 and rng.random() > MISSED_ROUND:
                rounds.append((d * 24 + visit + rng.uniform(0, 0.9), rng.uniform(0, 4)))
        self.rounds.append(rounds)

    # ---- time helpers -------------------------------------------------------

    def hour(self, when):
        """Hours since the start of the history, with the fraction kept."""
        return (when - self.t0).total_seconds() / 3600

    def when(self, hour):
        return self.t0 + timedelta(hours=float(hour))

    # ---- readings -----------------------------------------------------------

    def _total_at(self, i, hours):
        return np.interp(hours, np.arange(self.hours + 1), self.total[i])

    def collections(self, i, extra=()):
        """Crew rounds plus collections that people recorded in the website."""
        return sorted(self.rounds[i] + [(self.hour(t), 0.0) for t in extra])

    def level(self, i, hours, extra=()):
        """Sensor reading (0-100%) at each time in hours."""
        hours = np.atleast_1d(np.asarray(hours, float))
        done = self.collections(i, extra)
        at = np.array([-1e9] + [h for h, _ in done])
        left = np.array([0.0] + [r for _, r in done])
        k = np.searchsorted(at, hours, side="right") - 1
        since = self._total_at(i, hours) - np.where(k > 0, self._total_at(i, at[k]), 0)
        return np.clip(since + left[k], 0, 100)

    def level_start(self, hour):
        """Readings of every bin at one hour, as a starting point for a replay."""
        return np.array([self.level(i, hour)[0] for i in range(len(self.bins))])

    def last_collection(self, i, hour, extra=()):
        done = [h for h, _ in self.collections(i, extra) if h <= hour]
        return self.when(done[-1]) if done else None

    def observed(self, until, extra=None):
        """
        What the sensors alone can tell us up to a whole hour `until`:
        the waste added in each hour, and whether that hour was hidden because
        the bin was already full. The model only ever sees this.
        """
        extra = extra or {}
        n = len(self.bins)
        level = np.stack([self.level(i, np.arange(until + 1), extra.get(b["id"], ()))
                          for i, b in enumerate(self.bins)]) if n else np.zeros((0, until + 1))
        step = np.diff(level, axis=1)
        added = np.where(step < -1, level[:, 1:], np.maximum(step, 0))   # a drop is a collection
        return added, level[:, 1:] >= 99.9
