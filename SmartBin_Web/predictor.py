"""
Fill prediction with machine learning.

Question answered: "how much waste will this bin receive in the next h hours?"
for h = 1 to 48. Three gradient-boosted tree models are trained, one for each
quantile (10%, 50%, 90%). The middle one gives the expected time a bin becomes
full; the outer two give the earliest and latest reasonable time.

The outer two are then widened with conformal calibration on weeks the trees
never saw, so that an "80% window" really contains about 80% of outcomes.

The model uses sensor history only. It never sees the simulator's settings.
"""

import json
from datetime import datetime, timezone

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor

from SmartBin_Web.config import DATA, FULL_AT
from SmartBin_Web.registry import TYPES

HORIZON = 48                        # hours ahead
QUANTILES = (0.1, 0.5, 0.9)
WARM_UP = 28 * 24                   # hours of history needed before predicting
FEATURES = ("place type", "hours ahead", "hour now", "weekday now", "hour then",
            "weekday then", "holiday now", "holiday then", "added in last 3 h",
            "added in last 24 h", "daily average, last 7 days", "same hours yesterday",
            "same hours last week", "same hours, average of 4 weeks",
            "today against usual", "this week against usual")
BUCKETS = (3, 8, 16, 24, HORIZON)   # calibration groups by hours ahead
MODEL_FILE = "model.joblib"
METRICS_FILE = "model_metrics.json"


class History:
    """Prefix sums over observed waste, so any window can be read at once."""

    def __init__(self, world, until, extra=None):
        added, hidden = world.observed(until, extra)
        # A full bin hides what people still try to throw in. Use the bin's own
        # average for that hour of the day instead of zero.
        hours = world.hour_of[:until]
        for i in range(len(added)):
            seen = ~hidden[i]
            for h in np.unique(hours[hidden[i]]):
                same = seen & (hours == h)
                if same.any():
                    gap = hidden[i] & (hours == h)
                    added[i, gap] = np.maximum(added[i, gap], added[i, same].mean())
        zero = np.zeros((len(added), 1))
        self.sum = np.concatenate([zero, np.cumsum(added, axis=1)], axis=1)
        self.hidden = np.concatenate([zero, np.cumsum(hidden, axis=1)], axis=1)
        self.types = np.array([TYPES.index(b["type"]) for b in world.bins])
        self.world = world
        self.until = until

    def window(self, b, start, end):
        return self.sum[b, end] - self.sum[b, start]

    def features(self, b, t, h):
        """Rows for bins b, at hours t, looking h hours ahead."""
        w = self.world
        then = np.minimum(t + h, w.hours - 1)
        days = np.ceil(h / 24).astype(int) * 24
        weeks = [self.window(b, t - 168 * k, t - 168 * k + h) for k in (1, 2, 3, 4)]
        usual_day = np.mean([self.window(b, t - 168 * k - 12, t - 168 * k)
                             for k in (1, 2, 3)], axis=0)
        usual_week = self.window(b, t - 672, t) / 4
        return np.column_stack([
            self.types[b], h, w.hour_of[t], w.dow_of[t], w.hour_of[then], w.dow_of[then],
            w.holiday_of[b, t], w.holiday_of[b, then],
            self.window(b, t - 3, t), self.window(b, t - 24, t),
            self.window(b, t - 168, t) / 7,
            self.window(b, t - days, t - days + h),
            weeks[0], np.mean(weeks, axis=0),
            (self.window(b, t - 12, t) + 3) / (usual_day + 3),
            (self.window(b, t - 168, t) + 3) / (usual_week + 3)]).astype(float)


def bucket(h):
    return np.searchsorted(BUCKETS, h)


class Model:
    def __init__(self):
        self.trees, self.widen = {}, np.zeros((len(BUCKETS), 2))
        self.info = {}

    def fit(self, x, y, iterations=160):
        for q in QUANTILES:
            tree = HistGradientBoostingRegressor(
                loss="quantile", quantile=q, max_iter=iterations, learning_rate=0.08,
                max_leaf_nodes=31, min_samples_leaf=40, categorical_features=[0],
                monotonic_cst=[0, 1] + [0] * (len(FEATURES) - 2),   # more hours, more waste
                random_state=0)
            self.trees[q] = tree.fit(x, y)
        return self

    def raw(self, x):
        return np.column_stack([self.trees[q].predict(x) for q in QUANTILES])

    def calibrate(self, x, y):
        """Conformal step: move each outer line by the error seen on new weeks."""
        p, group = self.raw(x), bucket(x[:, 1])
        for g in range(len(BUCKETS)):
            m = group == g
            n = m.sum()
            level = min(1, 0.9 * (n + 1) / n)
            self.widen[g] = (np.quantile(p[m, 0] - y[m], level), np.quantile(y[m] - p[m, 2], level))
        return self

    def predict(self, x):
        """Waste added (% points): columns are early-low, expected, late-high."""
        p = self.raw(x)
        g = bucket(x[:, 1])
        p[:, 0] -= self.widen[g, 0]
        p[:, 2] += self.widen[g, 1]
        return np.sort(np.maximum(p, 0), axis=1)

    def curves(self, history, t, bins=None, steps=None):
        """
        Waste added after hour t, starting with 0. Shape (bins, steps + 1, 3).
        steps are the hours ahead, 1 to 48 when not given.
        """
        bins = np.arange(len(history.sum)) if bins is None else np.asarray(bins)
        steps = np.arange(1, HORIZON + 1) if steps is None else np.asarray(steps)
        b = np.repeat(bins, len(steps))
        h = np.tile(steps, len(bins))
        p = self.predict(history.features(b, np.full(len(b), t), h))
        p = np.maximum.accumulate(p.reshape(len(bins), len(steps), 3), axis=1)
        return np.concatenate([np.zeros((len(bins), 1, 3)), p], axis=1)


def hours_until(curve, target):
    """First time (hours, with fraction) a rising curve reaches target."""
    if target <= curve[0]:
        return 0.0
    if target > curve[-1]:
        return None
    k = int(np.searchsorted(curve, target))
    low, high = curve[k - 1], curve[k]
    return float(k - 1 + (target - low) / (high - low)) if high > low else float(k)


# ---- training and testing ----------------------------------------------------

def sample(history, start, end, n, rng):
    """Random (bin, time, hours ahead) examples whose answer is fully visible."""
    b = rng.integers(0, len(history.sum), n)
    h = rng.integers(1, HORIZON + 1, n)
    t = rng.integers(start, end - HORIZON, n)
    keep = history.hidden[b, t + h] == history.hidden[b, t]     # bin never full in the window
    b, t, h = b[keep], t[keep], h[keep]
    return history.features(b, t, h), history.window(b, t, t + h), (b, t, h)


def linear_trend(history, b, t, h):
    """The method of the first dashboard: extend the recent rate in a line."""
    return history.window(b, t - 3, t) / 3 * h


def evaluate(model, history, start, end, rng):
    """
    Compare the model with two simple methods on weeks it has never seen:
    a straight line from the last 3 hours, and the average of the same hours
    over the past 4 weeks (the strongest simple method we found).
    """
    x, y, (b, t, h) = sample(history, start, end, 40000, rng)
    p = model.predict(x)
    ways = {"model": p[:, 1], "average": x[:, 13], "linear": linear_trend(history, b, t, h)}
    edges = (1, 3, 6, 12, 24, 48)
    by_hours = []
    for lo, hi in zip((0,) + edges[:-1], edges):
        m = (h > lo) & (h <= hi)
        by_hours.append({"hours": hi, **{k: round(float(np.abs(v[m] - y[m]).mean()), 2)
                                         for k, v in ways.items()}})
    result = {
        "test_examples": int(len(y)),
        "mae": {k: round(float(np.abs(v - y).mean()), 2) for k, v in ways.items()},
        "mae_by_hours": by_hours,
        "window_coverage": round(float(((y >= p[:, 0]) & (y <= p[:, 2])).mean()), 3),
    }

    # How wrong is the predicted time of "90% full"?
    w = history.world
    errors = {"model": [], "average": [], "linear": []}
    for _ in range(2500):
        i, at = int(rng.integers(0, len(w.bins))), int(rng.integers(start, end - HORIZON))
        level = w.level(i, at)[0]
        need = FULL_AT - level
        if need <= 5:
            continue
        ahead = w.total[i, at:at + 25] - w.total[i, at]
        actual = hours_until(ahead, need)
        if actual is None:
            continue
        steps = np.arange(1, HORIZON + 1)
        row = history.features(np.full(HORIZON, i), np.full(HORIZON, at), steps)
        guesses = {"model": np.maximum.accumulate(model.predict(row)[:, 1]),
                   "average": row[:, 13], "linear": history.window(i, at - 3, at) / 3 * steps}
        for k, g in guesses.items():
            guess = hours_until(np.concatenate([[0], g]), need)
            errors[k].append(abs((HORIZON if guess is None else guess) - actual))
    result["eta_cases"] = len(errors["model"])
    result["eta_error_hours"] = {
        k: {"mean": round(float(np.mean(v)), 2), "median": round(float(np.median(v)), 2)}
        for k, v in errors.items()}
    return result


def importance(model, history, start, end, rng):
    """How much worse the error becomes when one input is shuffled."""
    x, y, _ = sample(history, start, end, 6000, rng)
    tree = model.trees[0.5]
    base = np.abs(tree.predict(x) - y).mean()
    out = []
    for j, name in enumerate(FEATURES):
        z = x.copy()
        z[:, j] = rng.permutation(z[:, j])
        out.append({"name": name, "gain": round(float(np.abs(tree.predict(z) - y).mean() - base), 2)})
    return sorted(out, key=lambda r: -r["gain"])


def save(model, metrics):
    DATA.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "sklearn": sklearn.__version__, "features": FEATURES},
                DATA / MODEL_FILE)
    metrics["trained_at"] = datetime.now(timezone.utc).isoformat()
    (DATA / METRICS_FILE).write_text(json.dumps(metrics, indent=2))


def load():
    """Return (model, metrics), or (None, None) when training is needed."""
    try:
        pack = joblib.load(DATA / MODEL_FILE)
        metrics = json.loads((DATA / METRICS_FILE).read_text())
    except Exception:           # missing, damaged or made by another version
        return None, None
    if pack.get("sklearn") != sklearn.__version__ or pack.get("features") != FEATURES:
        return None, None
    return pack["model"], metrics
