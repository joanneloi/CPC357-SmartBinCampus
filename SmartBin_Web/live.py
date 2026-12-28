"""
Real bins: ESP32 readings from ThingSpeak and their meaning.

BIN001 takes its channel from .streamlit/secrets.toml. Other real bins are added
on the Manage page and bring their own channel.
"""

from datetime import datetime, timedelta, timezone

import requests

from SmartBin_Web import storage
from SmartBin_Web.analytics import forecast, full_time, parse, segment
from SmartBin_Web.background import Refresher
from SmartBin_Web.config import LID_ALERT_AFTER, MYT, OFFLINE_AFTER, THINGSPEAK_URL, secret
from SmartBin_Web.registry import find, physical
from SmartBin_Web.schedule import MODES, build_schedule, decide, marked


def to_time(feed):
    return datetime.fromisoformat(feed["created_at"].replace("Z", "+00:00"))


def is_lid(feed):
    """The board sends field7 = 1 when the lid has been left open."""
    return str(feed.get("field7")) == "1"


def duration(seconds):
    s = int(max(0, seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60} s"
    if s < 86400:
        return f"{s // 3600} h {s % 3600 // 60} min"
    return f"{s // 86400} d {s % 86400 // 3600} h"


def run_start(items, time_of, matches):
    """Time when the latest unbroken run of matching items began."""
    start = None
    for item in reversed(items):
        t = time_of(item)
        if not matches(item) or (start and (start - t).total_seconds() > 60):
            break
        start = t
    return start


def get_status(feeds, rows, error):
    """Return (kind, message). kind is 'live', 'warning' or 'error'."""
    now = datetime.now(timezone.utc)
    if error:
        return "error", f"Cannot reach the cloud ({error}). Showing the last downloaded data."
    if not feeds:
        return "warning", "No data has been received yet. Check the board's power and Wi-Fi."
    latest = feeds[-1]
    age = (now - to_time(latest)).total_seconds()
    if age > OFFLINE_AFTER:
        extra = ""
        if is_lid(latest):
            since = run_start(feeds, to_time, is_lid)
            open_for = (to_time(latest) - since).total_seconds() + LID_ALERT_AFTER
            extra = (f" The last report says the lid is open; it had been open for about "
                     f"{duration(open_for)} when the device stopped reporting.")
        return "error", (f"Device offline: no message for {duration(age)}. "
                         f"Check the board's power and Wi-Fi.{extra}")
    if is_lid(latest):
        since = run_start(feeds, to_time, is_lid)
        open_for = (now - since).total_seconds() + LID_ALERT_AFTER
        return "warning", f"Lid open for about {duration(open_for)}. Please close the lid."
    if rows and not rows[-1]["valid"]:
        since = run_start(rows, lambda r: r["t"], lambda r: not r["valid"])
        return "error", (f"Sensor failure: no valid reading for {duration((now - since).total_seconds())}. "
                         "Check the sensor wiring and check that nothing is blocking it.")
    return "live", "Live: the bin is reporting normally."


# ---- download ---------------------------------------------------------------

RECENT = 500                # readings used on the page, almost 3 hours
MOST = 8000                 # the most that ThingSpeak returns, almost 2 days


def keys(bin_id):
    """(channel ID, read key) of a real bin, or None."""
    if bin_id == "BIN001":
        pair = secret("channel_id"), secret("read_key")
    else:
        b = find(bin_id) or {}
        pair = b.get("channel_id"), b.get("read_key")
    return pair if all(pair) else None


def configured(bin_id="BIN001"):
    return keys(bin_id) is not None


def download(bin_id, results):
    """Read the newest records of a private channel, oldest first."""
    channel, key = keys(bin_id)
    r = requests.get(f"{THINGSPEAK_URL}/channels/{channel}/feeds.json",
                     params={"api_key": key, "results": results,
                             "t": int(datetime.now().timestamp())}, timeout=10)
    r.raise_for_status()
    return sorted(r.json()["feeds"], key=to_time)


def clean(feeds):
    return parse([f for f in feeds if not is_lid(f)])


_feeds = {}                 # one Refresher per real bin


def _feed(bin_id):
    pair = keys(bin_id)
    if bin_id not in _feeds or _feeds[bin_id].keys != pair:     # new bin, or a new channel
        def fetch():
            try:
                saved = storage.last_entry(bin_id)
                feeds = download(bin_id, RECENT if saved else MOST)
                if saved and feeds and feeds[-1]["entry_id"] < saved:   # another or a cleared channel
                    storage.clear_readings(bin_id)
                    feeds = download(bin_id, MOST)
                storage.add_readings(bin_id, clean(feeds))
                return feeds[-RECENT:], None
            except Exception as e:
                return feed.value[0], type(e).__name__          # the message could contain the key
        feed = Refresher(fetch, keep=15, empty=([], None))
        feed.keys = pair
        _feeds[bin_id] = feed
    return _feeds[bin_id]


def readings(bin_id="BIN001", wait=0.0, first=4.0):
    """Return (feeds, rows, status kind, status message)."""
    if not configured(bin_id):
        return [], [], "setup", f"{bin_id} is not connected yet. Add the ThingSpeak channel to start."
    feeds, error = _feed(bin_id).get(wait, first)
    rows = clean(feeds)
    return (feeds, rows, *get_status(feeds, rows, error))


def summary(bin_id="BIN001"):
    """Short form used by the map."""
    feeds, rows, kind, message = readings(bin_id)
    good = [r for r in rows if r["valid"]]
    out = {"kind": kind, "message": message, "fill": None, "at": None, "eta_min": None, "rate": None,
           "lid": bool(feeds) and is_lid(feeds[-1]) and kind == "warning"}
    if good:
        out.update(fill=good[-1]["fill"], at=good[-1]["t"])
    if kind == "live" and rows:
        _, cycle, pending = segment(rows)
        p = forecast(cycle, pending)
        out.update(eta_min=p["eta"], rate=p["rate"])
    return out


def long_history(bin_id, days):
    """Average level from the saved readings: 5-minute steps, or hours for long periods."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    step = 300 if days <= 2 else 3600
    out, last = [], None
    for t, fill in storage.readings(bin_id, since, step):
        if last and (t - last).total_seconds() > step * 2:
            out.append([(last + timedelta(seconds=step)).isoformat(), None])        # break the line
        out.append([t.isoformat(), round(fill, 1)])
        last = t
    return {"readings": out, "collections": [c["collected_at"].isoformat() for c in
                                             storage.collections(bin_id, since)]}


# ---- the "Physical bin" page ----------------------------------------------------

def page(mode, wait=0.0, bin_id="BIN001"):
    """Everything the Physical bin page shows, ready for JSON."""
    now = datetime.now(timezone.utc)
    if mode not in MODES:
        mode = list(MODES)[0]
    feeds, rows, kind, message = readings(bin_id, wait)
    live = kind == "live" and bool(rows)
    events, cycle, pending = segment(rows)
    p = forecast(cycle, pending)
    next_round, level, action = decide(mode, rows, live, p, events, bin_id=bin_id)
    good = [r for r in rows if r["valid"]]
    last = good[-1] if good else None

    done = [(e["time"], "detected by the sensor") for e in events]
    done += [(t, "marked by the crew") for t in marked(bin_id)]
    done_at, how = max(done) if done else (None, None)

    line = []
    if live and p["eta"]:
        line = [[last["t"].isoformat(), last["fill"]],
                [(last["t"] + timedelta(minutes=p["eta"])).isoformat(), 90]]
    plan = build_schedule(mode=mode, rows=rows, eta=p["eta"] if live else None,
                          forecast_time=last["t"] if last else None, now=now, events=events,
                          bin_id=bin_id)
    return {
        "bin": bin_id, "name": find(bin_id)["name"],
        "bins": [{"id": b["id"], "name": b["name"]} for b in physical()],
        "configured": configured(bin_id), "kind": kind, "message": message, "mode": mode,
        "modes": list(MODES), "live": live,
        "fill": last["fill"] if last else None, "at": last["t"].isoformat() if last else None,
        "full": full_time(p["eta"], last["t"]) if live else None,
        "rate": p["rate"], "priority": p["priority"], "reason": p["reason"],
        "action": action, "level": level, "next_round": next_round.isoformat(),
        "collected_at": done_at.isoformat() if done_at else None, "collected_how": how,
        "readings": [[r["t"].isoformat(), r["fill"]] for r in rows], "forecast": line,
        "events": [{"at": e["time"].isoformat(), "before": round(e["before"]), "after": round(e["after"])}
                   for e in events],
        "rounds": [{"at": r["time"].isoformat(), "status": r["status"], "reason": r["reason"],
                    "fill": r["fill"], "minutes": round(r["remaining"])} for r in plan],
        "signal": feeds[-1].get("field6") if feeds else None,
    }


def csv(bin_id="BIN001"):
    lines = ["entry_id,time_myt,fill_percent,valid"]
    lines += [f"{r['id']},{r['t'].astimezone(MYT).isoformat()},"
              f"{'' if r['fill'] is None else r['fill']},{int(r['valid'])}" for r in readings(bin_id, 5)[1]]
    return "\n".join(lines) + "\n"
