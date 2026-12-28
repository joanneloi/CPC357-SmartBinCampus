"""
Problems that need a person, not a normal collection.

Sudden dumping is found by comparing the last hours with what the same hours
usually bring. The other checks compare two sources that should agree: the
sensor, the crew and the public.
"""

import numpy as np

JUMP_MIN = 15           # % points in one hour, below this is never an alert
JUMP_TIMES = 3.0        # and at least this many times the usual amount


def usual(history, b, h):
    """Average waste added in the hour h over the past 4 weeks."""
    return np.mean([history.window(b, h - 168 * k, h - 168 * k + 1) for k in (1, 2, 3, 4)], axis=0)


def is_jump(history, b, h):
    """True where the hour h brought far more waste than usual."""
    added = history.window(b, h, h + 1)
    return (added >= JUMP_MIN) & (added >= JUMP_TIMES * usual(history, b, h) + 4)


def recent_jump(history, b, t, hours=6):
    """Return (hours ago, % added, usual %) of the latest jump, or None."""
    for back in range(1, hours + 1):
        h = t - back
        if h >= 672 and bool(is_jump(history, b, h)):
            return back, float(history.window(b, h, h + 1)), float(usual(history, b, h))
    return None


def score_jumps(history, start, end):
    """Precision and recall against the dumping events put in the simulation."""
    w = history.world
    b, h = np.meshgrid(np.arange(len(w.bins)), np.arange(start, end), indexing="ij")
    found = is_jump(history, b.ravel(), h.ravel()).reshape(b.shape)
    true = w.dumps[:, start:end]
    hits = int((found & true).sum())
    return {"events": int(true.sum()), "alerts": int(found.sum()), "hits": hits,
            "precision": round(hits / max(1, int(found.sum())), 3),
            "recall": round(hits / max(1, int(true.sum())), 3)}
