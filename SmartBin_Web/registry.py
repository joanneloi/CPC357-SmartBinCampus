"""
The list of areas and bins.

bins.json is the starting list. Bins that a manager adds, moves or removes in
the website are kept in the database and laid over it, so the file stays as it
is. A real bin added in the website carries its own ThingSpeak channel.
"""

import json
import re
import threading

from SmartBin_Web import storage
from SmartBin_Web.config import PACKAGE

TYPES = ("campus", "food", "hospital", "mall", "market",
         "night_market", "park", "tourist", "transit")
FOOD_WASTE = {"food", "market", "night_market"}      # smells and attracts pests first
OUTDOOR = {"food", "market", "night_market", "park", "tourist", "transit"}
STATES = {"Johor": "JHR", "Kedah": "KDH", "Kelantan": "KTN", "Kuala Lumpur": "KUL", "Labuan": "LBN",
          "Melaka": "MLK", "Negeri Sembilan": "NSN", "Pahang": "PHG", "Penang": "PNG", "Perak": "PRK",
          "Perlis": "PLS", "Putrajaya": "PJY", "Sabah": "SBH", "Sarawak": "SWK", "Selangor": "SGR",
          "Terengganu": "TRG"}
PRIVATE = ("channel_id", "read_key")                 # never sent to a browser

_lock = threading.Lock()
_loaded = None
version = 0                                          # goes up with every change


def check(b, area_ids):
    """Raise ValueError with a sentence that the form can show."""
    if not 2 <= len(b["name"]) <= 60:
        raise ValueError("The name needs 2 to 60 letters.")
    if b["area"] not in area_ids:
        raise ValueError("Choose an area.")
    if b["type"] not in TYPES:
        raise ValueError("Choose a kind of place.")
    if not 10 <= b["litres"] <= 5000:
        raise ValueError("The size must be 10 to 5,000 litres.")
    if not (0.8 < b["lat"] < 7.6 and 99.5 < b["lon"] < 119.4):
        raise ValueError("The place must be inside Malaysia.")
    if b["source"] not in ("simulated", "thingspeak"):
        raise ValueError("Choose simulated or real.")


def _read_file():
    raw = json.loads((PACKAGE / "bins.json").read_text(encoding="utf-8"))
    return {a["id"]: a for a in raw["areas"]}, {b["id"]: b for b in raw["bins"]}


def original():
    """The simulated bins of bins.json. Training uses these, so its results are repeatable."""
    return [b for b in _read_file()[1].values() if b["source"] == "simulated"]


def load():
    global _loaded
    with _lock:
        if _loaded is None:
            areas_, bins_ = _read_file()
            for base, table in ((areas_, "area"), (bins_, "bin")):
                for key, data in storage.changes(table).items():
                    if data is None:
                        base.pop(key, None)
                    else:
                        base[key] = data
            for b in bins_.values():
                check(b, areas_)
            _loaded = areas_, sorted(bins_.values(), key=lambda b: int(b["id"][3:]))
        return _loaded


def _changed():
    global _loaded, version
    with _lock:
        _loaded = None
        version += 1


def areas():
    return load()[0]


def known_areas():
    """Also areas whose bins were all removed; the training data still uses them."""
    return {**_read_file()[0], **areas()}


def bins(area=None):
    return [b for b in load()[1] if area in (None, "", b["area"])]


def find(bin_id):
    return next((b for b in load()[1] if b["id"] == bin_id), None)


def simulated():
    return [b for b in load()[1] if b["source"] == "simulated"]


def physical():
    return [b for b in load()[1] if b["source"] == "thingspeak"]


def public(b):
    """A bin without its ThingSpeak keys."""
    return {k: v for k, v in b.items() if k not in PRIVATE}


# ---- changes by a manager --------------------------------------------------------

def save_bin(form, bin_id=None):
    """Add a bin, or change bin_id. form holds the fields of the Manage page."""
    old = find(bin_id) if bin_id else None
    if bin_id and old is None:
        raise ValueError("This bin does not exist.")
    try:
        b = {"id": bin_id, "name": " ".join(str(form["name"]).split()), "area": str(form["area"]),
             "type": str(form["type"]), "litres": int(form["litres"]),
             "lat": round(float(form["lat"]), 6), "lon": round(float(form["lon"]), 6),
             "source": str(form.get("source", "simulated"))}
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("Fill in every field and choose a place on the map.") from None
    if b["area"] == "new":
        b["area"] = _save_area(form, b)
    check(b, areas())
    if b["source"] == "thingspeak" and bin_id != "BIN001":      # BIN001 reads secrets.toml
        channel = str(form.get("channel_id") or "").strip()
        key = str(form.get("read_key") or "").strip()
        same = old and old["source"] == "thingspeak" and channel == str(old.get("channel_id"))
        if same and not key:
            key = old["read_key"]                   # an empty field keeps the saved key
        if not re.fullmatch(r"\d{1,12}", channel) or not re.fullmatch(r"\w{8,40}", key):
            raise ValueError("A real bin needs its ThingSpeak channel ID and its read key.")
        b.update(channel_id=channel, read_key=key)
    if bin_id is None:
        used = [int(k[3:]) for k in {*_read_file()[1], *storage.changes("bin")}]
        b["id"] = f"BIN{max(used) + 1:03d}"         # a removed number is never used again
    storage.save_change("bin", b["id"], b)
    _changed()
    return b["id"]


def _save_area(form, b):
    name, state = " ".join(str(form.get("area_name", "")).split()), form.get("state")
    if not 2 <= len(name) <= 40:
        raise ValueError("Give the new area a name.")
    if state not in STATES:
        raise ValueError("Choose the state of the new area.")
    key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not key or key in ("new",) or key in areas() or name.lower() in {a["name"].lower() for a in areas().values()}:
        raise ValueError("This area name is already used. Choose it from the list.")
    check({**b, "area": key}, {key})                # do not keep an area for a bad bin
    storage.save_change("area", key, {"id": key, "name": name, "state": state,
                                      "holiday_code": STATES[state], "lat": b["lat"], "lon": b["lon"]})
    _changed()
    return key


def remove_bin(bin_id):
    b = find(bin_id)
    if b is None:
        raise ValueError("This bin does not exist.")
    if bin_id == "BIN001":
        raise ValueError("BIN001 is the bin of this project and cannot be removed.")
    storage.save_change("bin", bin_id, None)
    _changed()
    if not bins(b["area"]):                         # the area is empty now
        storage.save_change("area", b["area"], None)
        _changed()
