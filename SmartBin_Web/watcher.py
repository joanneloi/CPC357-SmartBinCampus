"""
Watches all bins while the website runs, also when nobody has it open.

Every minute it compares the problems of now with the open notices. New ones
appear under the bell on every page. Problems of real bins, and every fire, are
also sent to Telegram when a bot is set up in secrets.toml.
"""

import logging
import threading

import requests

from SmartBin_Web import storage
from SmartBin_Web.config import secret
from SmartBin_Web.registry import areas

log = logging.getLogger(__name__)
EVERY = 60                  # seconds
TELEGRAM = "https://api.telegram.org"
TEXT = {
    "full": "is full ({fill}%)",
    "offline": "has stopped sending. Check the power and the Wi-Fi",
    "lid": "has an open lid",
    "jump": "got {added}% of waste in one hour. Usual: {usual}%",
    "disagree": "is reported as overflowing by {count} people, but the sensor says {fill}%",
    "fire": "has a report of fire or smoke. Call 999",
    "not_emptied": "was marked as emptied, but the sensor still reads {fill}%",
    "damaged": "is reported as broken",
}


def problems(rows):
    """{(bin id, kind): facts} for everything that needs a person now."""
    out = {}
    for b in rows:
        if b["status"] == "full":
            out[b["id"], "full"] = {"fill": round(b["fill"])}
        for a in b["alerts"]:
            out[b["id"], a["code"]] = {k: v for k, v in a.items() if k != "code"}
        if any(r["kind"] == "damaged" for r in b["reports"]):
            out[b["id"], "damaged"] = {}
    return out


def telegram(text):
    """Send one message. Returns True when Telegram accepted it."""
    token, chat = secret("telegram_token"), secret("telegram_chat")
    if not (token and chat):
        return False
    try:
        r = requests.post(f"{TELEGRAM}/bot{token}/sendMessage", timeout=10,
                          json={"chat_id": chat, "text": text, "disable_web_page_preview": True})
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        log.warning("Telegram message not sent: %s", type(e).__name__)      # the address holds the token
        return False


def message(b, kind, facts):
    where = areas()[b["area"]]["name"]
    return (f"SmartBin: {b['name']}, {where} ({b['id']}) {TEXT[kind].format(**facts)}.\n"
            f"https://www.google.com/maps/search/?api=1&query={b['lat']},{b['lon']}")


def check(engine):
    """One round. Returns the new notices."""
    rows = {b["id"]: b for b in engine.map()["bins"]}
    new = storage.sync_notices(problems(rows.values()))
    for n in new:
        b = rows[n["bin_id"]]
        if b["source"] == "thingspeak" or n["kind"] == "fire":
            telegram(message(b, n["kind"], n["facts"]))
    return new


def start(engine):
    """Run check() every minute in the background."""
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                check(engine)
            except Exception:                   # one bad round must not end the watch
                log.exception("The watcher skipped a round")
            stop.wait(EVERY)

    threading.Thread(target=loop, daemon=True, name="watcher").start()
    return stop
