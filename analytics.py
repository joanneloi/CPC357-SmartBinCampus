import math
from datetime import datetime, timedelta, timezone
import numpy as np


def parse(feeds):
    rows = []
    for f in feeds:
        t = datetime.fromisoformat(f["created_at"].replace("Z", "+00:00"))
        try:
            fill = float(f["field2"])
            valid = (int(f["field3"]) == 1 and int(f["field4"]) >= 3
                     and math.isfinite(fill) and 0 <= fill <= 100)
        except (KeyError, TypeError, ValueError):
            fill, valid = None, False
        rows.append({"id": f["entry_id"], "t": t,
                     "fill": fill if valid else None, "valid": valid})
    return sorted(rows, key=lambda r: (r["t"], r["id"]))


def segment(rows):
    """Return suspected collections, the current cycle, and a pending flag."""
    events, cycle, pending, prev, before = [], [], [], None, None
    for row in rows:
        gap = prev and (row["t"] - prev["t"]).total_seconds() > 40
        if not row["valid"] or gap:
            cycle, pending, prev = [], [], None
            if not row["valid"]:
                continue
        f = row["fill"]
        if pending:
            if f <= 25:
                pending.append(row)
                if len(pending) == 3:
                    events.append({"time": pending[0]["t"], "before": before, "after": f})
                    cycle, pending = pending.copy(), []
            else:
                pending, cycle = [], [row]
        elif prev and prev["fill"] - f >= 40:
            recent = [r["fill"] for r in cycle[-6:]]   # read before cycle is reset
            cycle = [row]
            if f <= 25:
                before, pending = float(np.median(recent)), [row]
        else:
            cycle.append(row)
        prev = row
    return events, cycle, bool(pending)


def full_time(eta, start):
    """Text such as '22:45 (in 5 min)'. start is the time the estimate counts from."""
    if eta is None:
        return "Unknown"
    if eta == 0:
        return "Full now"
    at = (start + timedelta(minutes=eta)).astimezone(timezone(timedelta(hours=8)))
    return f"{at:%H:%M} (in {max(1, round(eta))} min)"


def forecast(cycle, pending=False):
    out = {"rate": None, "eta": None, "priority": "Unknown", "reason": "Learning"}
    if not cycle:
        return out
    fill, end = cycle[-1]["fill"], cycle[-1]["t"]
    if fill >= 90:
        return dict(out, eta=0.0, priority="Critical", reason="Threshold reached")
    if pending:
        return dict(out, reason="Checking collection")
    w = [r for r in cycle if (end - r["t"]).total_seconds() <= 180]
    if len(w) < 5 or (end - w[0]["t"]).total_seconds() < 80:
        return out
    x = np.array([(r["t"] - w[0]["t"]).total_seconds() / 60 for r in w])
    y = np.array([r["fill"] for r in w])
    raw = y.astype(float)
    y = raw.copy()
    y[1:-1] = [np.median(raw[i-1:i+2]) for i in range(1, len(raw) - 1)]  # remove single spikes
    for i in range(1, len(y)):
        drop = y[i-1] - y[i]
        if drop > 3:          # compression or settling, not just noise
            y[:i] -= drop     # shift earlier readings down to match
    if np.ptp(y) == 0:
        return dict(out, reason="Level not changing")
    m, b = np.polyfit(x, y, 1)
    r2 = 1 - np.sum((y - (m * x + b)) ** 2) / np.sum((y - y.mean()) ** 2)
    if m < 1 or r2 < 0.5:
        return dict(out, reason="Unstable or slow trend")
        
    eta = float((90 - fill) / m)
    if eta > 15:
        return dict(out, rate=float(m), reason="Beyond 15 min horizon")
    priority = "High" if eta <= 2 else "Medium" if eta <= 5 else "Low"
    return dict(out, rate=float(m), eta=eta, priority=priority, reason="Valid forecast")
