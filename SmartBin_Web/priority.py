"""
Which bin first? A score from 0 to 100 that can be explained.

Each part returns its points and the fact behind them, so the website can tell
the collector why a bin is on top of the list.
"""

from math import exp

from SmartBin_Web.config import FULL_AT, NEAR_FULL_AT
from SmartBin_Web.registry import FOOD_WASTE, OUTDOOR

HIGH_WITHIN, MEDIUM_WITHIN = 4, 12      # hours until 90%


def score(b, fill, eta_h, reports, rain):
    """Return (points, label, reasons). reasons are sorted, biggest first."""
    parts = [("fill", 45 * min(1, fill / FULL_AT), {"fill": round(fill)})]
    if eta_h is not None:
        parts.append(("soon", 30 * exp(-eta_h / 8), {"hours": round(eta_h, 1)}))
    if reports:
        parts.append(("reports", min(15, 7.5 * reports), {"count": reports}))
    if b["type"] in FOOD_WASTE:
        parts.append(("food", 5 * min(1, fill / NEAR_FULL_AT), {}))
    if rain and rain["heavy"] and b["type"] in OUTDOOR and fill >= NEAR_FULL_AT:
        parts.append(("rain", 5, {"mm": rain["mm"], "chance": rain["chance"]}))
    parts.sort(key=lambda p: -p[1])
    points = round(sum(p[1] for p in parts))
    reasons = [{"code": code, "points": round(pts), **facts} for code, pts, facts in parts if pts >= 1]

    if fill >= FULL_AT:
        label = "critical"
    elif eta_h is not None and eta_h <= HIGH_WITHIN or reports >= 2:
        label = "high"
    elif eta_h is not None and eta_h <= MEDIUM_WITHIN:
        label = "medium"
    else:
        label = "low"
    return points, label, reasons


def colour(fill, online=True):
    """Map status: full (red), near (orange), clean (green), offline (grey)."""
    if not online or fill is None:
        return "offline"
    return "full" if fill >= FULL_AT else "near" if fill >= NEAR_FULL_AT else "clean"
