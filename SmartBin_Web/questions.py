"""
Answers short questions in English or Bahasa Malaysia, such as

    Which bins in George Town are full tonight?
    Bila tong Chowrasta penuh?

It looks for three things in the sentence: a place, a time and what is asked.
Every answer is taken from the same data as the map. It is not a chatbot: when
it does not understand, it says so and shows examples.
"""

import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from SmartBin_Web.config import FULL_AT, MYT
from SmartBin_Web.engine import AHEAD
from SmartBin_Web.registry import areas, bins

SHORT = {"gt": "george-town", "georgetown": "george-town", "usm": "usm-bayan-lepas", "bayan lepas": "usm-bayan-lepas",
         "kl": "kuala-lumpur", "kuala lumpur": "kuala-lumpur", "pj": "petaling-jaya", "petaling jaya": "petaling-jaya",
         "subang": "petaling-jaya", "melaka": "melaka", "malacca": "melaka", "jb": "johor-bahru",
         "kb": "kota-bharu", "kk": "kota-kinabalu"}
COMMON = {"bin", "bins", "tong", "the", "di", "in", "at", "street", "jalan", "lebuh", "market", "pasar",
          "mall", "hospital", "park", "malam", "pagi", "petang", "night", "baru", "area", "kawasan", "city", "town", "central", "square"}

# what is asked -> words, tried in this order
ASKS = [
    ("route", r"\b(route|drive|path|trip|laluan|perjalanan)\b"),
    ("rain", r"\b(rain|weather|storm|hujan|cuaca)\b"),
    ("problem", r"\b(problems?|broken|offline|faults?|reports?|dumping|masalah|rosak|laporan|isyarat)\b"),
    ("worst", r"\b(which|what|mana)\b.*\b(area|town|city|kawasan|bandar)\b|\b(kawasan|bandar) mana\b|\b(worst|teruk)\b"),
    ("when", r"\b(when|bila|how long|berapa lama|what time|pukul berapa)\b"),
    ("first", r"\b(first|urgent|priority|start with|dahulu|dulu|segera|keutamaan)\b"),
    ("clean", r"\b(clean|empty|emptied|bersih|kosong)\b"),
    ("level", r"\b(how full|level|percent|berapa penuh|tahap|peratus)\b"),
    ("full", r"\b(full|overflow\w*|collect|penuh|melimpah|kutip)\b"),
]

EN = {
    "now": "now", "at": "around {time}",
    "full": "Expected to be full {time} in {place}: {n} of {all} bins. {list}.",
    "full_now": "Full now in {place}: {n} of {all} bins. {list}.",
    "full_none": "No bin in {place} is expected to be full {time}.",
    "bin_at": "{name} is expected to be {fill}% full {time}.",
    "level": "{name} is {fill}% full now.",
    "when": "{name} should be full around {time}. The earliest is {early}, the latest {late}.",
    "when_one": "{name} should be full around {time}.",
    "when_now": "{name} is full now, at {fill}%.",
    "when_never": "{name} is {fill}% full and should not be full in the next 2 days.",
    "no_signal": "{name} has no signal, so its level is not known.",
    "when_area": "The next bins to become full in {place}: {list}.",
    "first": "Start with {list}. These are the most urgent bins in {place}.",
    "clean": "Clean now in {place}: {n} of {all} bins.",
    "worst": "{place} has the most full bins: {n} of {all}. After it: {list}.",
    "worst_none": "No area has a full bin now.",
    "rain": "{place}: {mm} mm of rain expected in the next 6 hours, chance {chance}%.",
    "rain_none": "The rain forecast is not available now.",
    "rain_list": "Most rain in the next 6 hours: {list}.",
    "problem": "To check in {place}: {list}.",
    "problem_none": "No open problems in {place}.",
    "route": "Choose the area and press Plan my route.",
    "route_area": "Open {place} and press Plan my route. Full bins now: {n}.",
    "far": "The prediction for a chosen time reaches 24 hours ahead.",
    "help": "I did not understand. Try one of these.",
}
MS = {
    "now": "sekarang", "at": "sekitar {time}",
    "full": "Dijangka penuh {time} di {place}: {n} daripada {all} tong. {list}.",
    "full_now": "Sudah penuh di {place}: {n} daripada {all} tong. {list}.",
    "full_none": "Tiada tong di {place} dijangka penuh {time}.",
    "bin_at": "{name} dijangka {fill}% penuh {time}.",
    "level": "{name} kini {fill}% penuh.",
    "when": "{name} dijangka penuh sekitar {time}. Paling awal {early}, paling lewat {late}.",
    "when_one": "{name} dijangka penuh sekitar {time}.",
    "when_now": "{name} sudah penuh, {fill}%.",
    "when_never": "{name} kini {fill}% penuh dan tidak dijangka penuh dalam 2 hari.",
    "no_signal": "{name} tiada isyarat, jadi tahapnya tidak diketahui.",
    "when_area": "Tong yang akan penuh seterusnya di {place}: {list}.",
    "first": "Mula dengan {list}. Ini tong paling segera di {place}.",
    "clean": "Bersih sekarang di {place}: {n} daripada {all} tong.",
    "worst": "{place} mempunyai paling banyak tong penuh: {n} daripada {all}. Selepas itu: {list}.",
    "worst_none": "Tiada kawasan yang mempunyai tong penuh sekarang.",
    "rain": "{place}: {mm} mm hujan dijangka dalam 6 jam, kebarangkalian {chance}%.",
    "rain_none": "Ramalan hujan tidak tersedia sekarang.",
    "rain_list": "Hujan paling banyak dalam 6 jam: {list}.",
    "problem": "Perlu diperiksa di {place}: {list}.",
    "problem_none": "Tiada masalah terbuka di {place}.",
    "route": "Pilih kawasan dan tekan Rancang laluan saya.",
    "route_area": "Buka {place} dan tekan Rancang laluan saya. Tong penuh sekarang: {n}.",
    "far": "Ramalan untuk masa yang dipilih terhad kepada 24 jam akan datang.",
    "help": "Saya tidak faham. Cuba salah satu soalan ini.",
}
EXAMPLES = {
    "en": ["Which bins in George Town are full tonight?", "When will Chowrasta Market be full?",
           "Which bin first in KL?", "Which area is the worst?"],
    "ms": ["Tong mana di George Town penuh malam ini?", "Bila Chowrasta Market penuh?",
           "Tong mana dahulu di KL?", "Kawasan mana paling teruk?"],
}


def plain(text):
    return re.sub(r"[^a-z0-9: ]+", " ", text.lower()).strip()


def find_bin(words, inside=None, near=None):
    """(bin, its words in the question). Small spelling mistakes are accepted."""
    places = {w for a in areas().values() for w in plain(a["name"] + " " + a["state"]).split()} | set(SHORT)
    tokens = [t for t in words.split() if t not in COMMON and t not in places]
    best = (0.0, None, ())
    for b in bins():
        if inside and b["area"] not in inside:
            continue
        name = plain(b["name"])
        if re.search(rf"\b{b['id'].lower()}\b|\b{re.escape(name)}\b", words):
            return b, [b["id"].lower(), *name.split()]
        # words like "market" or "Ipoh" alone do not point to one bin
        own = [w for w in name.split() if w not in COMMON and w not in places]
        hits = [max(((SequenceMatcher(None, w, t).ratio(), t) for t in tokens), default=(0, "")) for w in own]
        good = [(h, t) for h, t in hits if h >= 0.84]
        if own and len(good) / len(own) >= 0.5:
            score = sum(h for h, _ in good) / len(own) + (0.05 if b["area"] == near else 0)
            if score > best[0]:
                best = score, b, [t for _, t in good] + name.split()
    return best[1], best[2]


def find_place(words):
    """(area ids, name, its words in the question). A state can hold several areas."""
    for key, a in areas().items():
        if re.search(rf"\b{re.escape(plain(a['name']))}\b", words):
            return [key], a["name"], plain(a["name"]).split()
    for word, key in SHORT.items():
        if key in areas() and re.search(rf"\b{word}\b", words):
            return [key], areas()[key]["name"], word.split()
    for state in {a["state"] for a in areas().values()}:
        if re.search(rf"\b{state.lower()}\b", words):
            return [k for k, a in areas().items() if a["state"] == state], state, state.lower().split()
    return [], None, []


def find_hours(words, now):
    """Hours from now that the question is about; 0 means now, None means later than 24 h."""
    m = re.search(r"\b(?:in|within|dalam)\s+(\d{1,2})\s*(?:h|hours?|jam)\b", words) or \
        re.search(r"\b(\d{1,2})\s*jam\s+lagi\b", words)
    if m:
        return int(m[1]) if int(m[1]) <= AHEAD else None
    tomorrow = bool(re.search(r"\b(tomorrow|esok)\b", words))
    clock = None
    m = re.search(r"\b(?:at|by|pukul|jam)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|pagi|petang|malam|tengah hari)?\b", words)
    if m and int(m[1]) <= 24:
        clock = int(m[1]) % 24 + int(m[2] or 0) / 60
        if m[3] in ("pm", "petang", "malam", "tengah hari") and clock < 12:
            clock += 12
        if m[3] in ("am", "pagi") and int(m[1]) == 12:
            clock -= 12
    else:
        for pattern, hour in ((r"\b(tonight|malam|evening)\b", 21), (r"\b(morning|pagi)\b", 8),
                              (r"\b(noon|lunch|tengah hari)\b", 12), (r"\b(afternoon|petang)\b", 16)):
            if re.search(pattern, words):
                clock = hour
                break
    if clock is None:
        return (AHEAD if tomorrow else 0)
    here = now.hour + now.minute / 60
    ahead = clock - here + (24 if tomorrow else 0)
    if ahead <= 0 and not tomorrow:
        ahead += 24 if clock < here - 1 else 0          # "8 am" asked at noon means the next one
    ahead = max(0, ahead)
    return ahead if ahead <= AHEAD else None


def answer(engine, text, lang="en", area=None):
    """Return {"text", "bins", "area", "ahead", "examples"} for one question."""
    say, data = (MS if lang == "ms" else EN), engine.map()
    now = datetime.fromisoformat(data["now"]).astimezone(MYT)
    words = plain(text)[:200]
    inside, here, used = find_place(words)
    b, name = find_bin(words, inside, area)
    rest = " ".join(w for w in words.split() if w not in {*used, *name})    # "Town" is not "which town"
    ask = next((k for k, pattern in ASKS if re.search(pattern, rest)), None)
    if not inside and not b and area in areas():        # the area that is open on the map
        inside, here = [area], areas()[area]["name"]
    here, place = here or "Malaysia", inside[0] if len(inside) == 1 else None
    hours = find_hours(words, now)
    out = {"bins": [], "area": place, "ahead": 0, "examples": []}

    def clock(at):
        t = datetime.fromisoformat(at).astimezone(MYT)
        days = (t.date() - now.date()).days
        if days == 0:
            return f"{t:%H:%M}"
        if lang == "ms":
            word = "esok" if days == 1 else ("Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad")[t.weekday()]
        else:
            word = "tomorrow" if days == 1 else f"{t:%A}"
        return f"{word} {t:%H:%M}"

    def then(r):
        """Expected level at the time of the question, between two whole hours."""
        k = min(int(hours), AHEAD - 1)
        return r["curve"][k] + (r["curve"][k + 1] - r["curve"][k]) * (hours - k)

    def reply(key, rows=(), **values):
        out.update(text=say[key].format(**values), bins=[r["id"] for r in rows])
        return out

    if hours is None:
        return reply("far")
    if ask is None and b is None:
        out["examples"] = EXAMPLES["ms" if lang == "ms" else "en"]
        return reply("help")

    rows = [r for r in data["bins"] if not inside or r["area"] in inside]

    if b and ask not in ("rain", "worst", "route", "problem"):
        r = next(x for x in data["bins"] if x["id"] == b["id"])
        out["area"] = r["area"]
        if r["status"] == "offline" or r["fill"] is None:
            return reply("no_signal", [r], name=r["name"])
        fill = round(r["fill"])
        if ask != "level" and hours and r["curve"]:
            out["ahead"] = round(hours)
            at = (now + timedelta(hours=hours)).isoformat()
            return reply("bin_at", [r], name=r["name"], fill=round(then(r)), time=say["at"].format(time=clock(at)))
        if ask == "level" or ask is None:
            return reply("level", [r], name=r["name"], fill=fill)
        if r["status"] == "full":
            return reply("when_now", [r], name=r["name"], fill=fill)
        if not r["eta"]:
            return reply("when_never", [r], name=r["name"], fill=fill)
        if r["early"] and r["late"]:
            return reply("when", [r], name=r["name"], time=clock(r["eta"]), early=clock(r["early"]), late=clock(r["late"]))
        return reply("when_one", [r], name=r["name"], time=clock(r["eta"]))

    def names(found, most=5, note=None):
        shown = [f"{r['name']}{f' ({note(r)})' if note else ''}" for r in found[:most]]
        return ", ".join(shown) + (f", +{len(found) - most}" if len(found) > most else "")

    if ask == "rain":
        if not any(a["rain"] for a in data["areas"]):
            return reply("rain_none")
        if place:
            return reply("rain", place=here, **{k: next(a for a in data["areas"] if a["id"] == place)["rain"][k]
                                                for k in ("mm", "chance")})
        wet = sorted((a for a in data["areas"] if a["rain"]), key=lambda a: -a["rain"]["mm"])
        return reply("rain_list", list=names(wet[:3], 3, lambda a: f"{a['rain']['mm']} mm"))
    if ask == "problem":
        found = [r for r in rows if r["alerts"] or r["reports"]]
        return reply("problem", found, place=here, list=names(found)) if found else \
            reply("problem_none", place=here)
    if ask == "worst":
        top = sorted(data["areas"], key=lambda a: (-a["count"].get("full", 0), -a["count"].get("near", 0)))
        if not top[0]["count"].get("full"):
            return reply("worst_none")
        out["area"] = top[0]["id"]
        return reply("worst", place=top[0]["name"], n=top[0]["count"]["full"], all=top[0]["bins"],
                     list=names(top[1:3], 2, lambda a: a["count"].get("full", 0)))
    full = [r for r in rows if r["status"] == "full"]
    if ask == "route":
        return reply("route_area", place=here, n=len(full)) if place else reply("route")
    if ask == "clean":
        clean = [r for r in rows if r["status"] == "clean"]
        return reply("clean", clean, n=len(clean), all=len(rows), place=here)
    if ask == "first":
        found = sorted((r for r in rows if r["priority"] != "unknown"), key=lambda r: -r["score"])[:3]
        return reply("first", found, place=here, list=names(found, 3, lambda r: f"{round(r['fill'])}%"))
    if ask == "when":
        found = sorted((r for r in rows if r["eta"] and r["status"] != "full"), key=lambda r: r["eta"])[:4]
        return reply("when_area", found, place=here, list=names(found, 4, lambda r: clock(r["eta"]))) if found \
            else reply("full_none", place=here, time=say["now"])
    if hours:                                           # full, at a later time
        found = [r for r in rows if r["curve"] and then(r) >= FULL_AT]
        at = say["at"].format(time=clock((now + timedelta(hours=hours)).isoformat()))
        out["ahead"] = round(hours)
        found.sort(key=then, reverse=True)
        return reply("full", found, n=len(found), all=len(rows), place=here, time=at, list=names(found)) if found \
            else reply("full_none", place=here, time=at)
    full.sort(key=lambda r: -r["score"])
    return reply("full_now", full, n=len(full), all=len(rows), place=here, list=names(full)) if full \
        else reply("full_none", place=here, time=say["now"])
