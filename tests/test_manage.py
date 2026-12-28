"""Bins added in the website, notices, records, round times and questions."""

import csv
import io
from datetime import timedelta

import pytest

from fake_thingspeak import feeds
from SmartBin_Web import live, questions, registry, storage, watcher

GOOD = {"name": "Batu Ferringhi Beach", "area": "george-town", "type": "park", "litres": 660,
        "lat": 5.4750, "lon": 100.2480, "source": "simulated"}


def on_map(client, bin_id):
    return next((b for b in client.get("/api/map").json["bins"] if b["id"] == bin_id), None)


# ---- bins ----

def test_add_move_and_remove_a_bin(client):
    new = client.post("/api/bins", json=GOOD).json["id"]
    assert new == "BIN095"
    b = on_map(client, new)
    assert b["fill"] is not None and len(b["curve"]) == 25      # it is predicted at once
    assert client.get(f"/api/bin/{new}/history").status_code == 200
    client.post("/api/bins", json={**GOOD, "id": new, "lat": 5.4760})
    assert on_map(client, new)["lat"] == 5.4760
    assert client.post("/api/bins/remove", json={"id": new}).status_code == 200
    assert on_map(client, new) is None
    assert client.post("/api/bins", json=GOOD).json["id"] == "BIN096"       # old numbers are not reused


def test_new_area_appears_and_goes_with_its_last_bin(client):
    form = {**GOOD, "area": "new", "area_name": "Taiping", "state": "Perak", "lat": 4.85, "lon": 100.74}
    new = client.post("/api/bins", json=form).json["id"]
    assert "taiping" in {a["id"] for a in client.get("/api/map").json["areas"]}
    assert client.post("/api/bins", json=form).status_code == 400           # the name is used
    assert client.post("/api/route", json={"area": "taiping", "pick": "all"}).json["stops"][0]["id"] == new
    client.post("/api/bins/remove", json={"id": new})
    assert "taiping" not in {a["id"] for a in client.get("/api/map").json["areas"]}


@pytest.mark.parametrize("bad", [{"name": ""}, {"area": "x"}, {"type": "x"}, {"litres": 0}, {"lat": 48.8, "lon": 2.3},
                                 {"lat": "north"}, {"lat": "nan"}, {"source": "magic"}, {"source": "thingspeak"},
                                 {"area": "new", "area_name": "", "state": "Perak"},
                                 {"area": "new", "area_name": "Paris", "state": "France"}])
def test_bad_bins_are_refused_with_a_reason(client, bad):
    r = client.post("/api/bins", json={**GOOD, **bad})
    assert r.status_code == 400 and len(r.json["error"]) > 10
    assert len(registry.bins()) == 94 and len(registry.areas()) == 11


def test_bin001_cannot_be_removed(client):
    assert client.post("/api/bins/remove", json={"id": "BIN001"}).status_code == 400


def test_second_real_bin_with_its_own_channel(client, monkeypatch):
    asked = []
    monkeypatch.setattr(live, "download", lambda bin_id, n: asked.append(live.keys(bin_id)) or feeds())
    form = {**GOOD, "source": "thingspeak", "channel_id": "123456", "read_key": "SECRETKEY1234567"}
    new = client.post("/api/bins", json=form).json["id"]
    assert client.get(f"/api/live?bin={new}").json["live"]
    assert ("123456", "SECRETKEY1234567") in asked
    assert on_map(client, new)["source"] == "thingspeak"
    everything = client.get("/api/map").text + client.get("/api/manage").text + client.get(f"/api/live?bin={new}").text
    assert "SECRETKEY" not in everything
    client.post("/api/bins", json={**form, "id": new, "read_key": ""})      # an empty key keeps the old one
    assert registry.find(new)["read_key"] == "SECRETKEY1234567"


# ---- notices ----

def test_notices_start_once_and_end(client, engine):
    first = watcher.check(engine)
    assert first and watcher.check(engine) == []
    full = next(n for n in first if n["kind"] == "full")
    assert any(n["id"] == full["id"] for n in client.get("/api/notices").json["rows"])
    storage_now, storage.now = storage.now, lambda: engine.time
    try:
        client.post("/api/collect", json={"bin_id": full["bin_id"]})
        engine.time += timedelta(seconds=1)
        engine.changed()
        watcher.check(engine)
    finally:
        storage.now = storage_now
    assert all(n["id"] != full["id"] for n in client.get("/api/notices").json["rows"])


def test_seen_notices_are_kept_per_person(client, crew, engine):
    last = max(n["id"] for n in watcher.check(engine))
    client.post("/api/notices/seen", json={"id": last})
    assert client.get("/api/notices").json["seen"] == last
    assert crew.get("/api/notices").json["seen"] == 0


def test_telegram_only_for_real_bins_and_fire(client, engine, visitor, monkeypatch):
    monkeypatch.setenv("SMARTBIN_TELEGRAM_TOKEN", "token")
    monkeypatch.setenv("SMARTBIN_TELEGRAM_CHAT", "42")
    sent = []

    class Answer:
        def raise_for_status(self): pass
    monkeypatch.setattr(watcher.requests, "post", lambda url, json, **k: sent.append((url, json)) or Answer())
    watcher.check(engine)                                   # many simulated bins are full: no message
    assert all("BIN001" in j["text"] for _, j in sent)
    sent.clear()
    visitor.post("/api/report", json={"bin_id": "BIN020", "kind": "fire"})
    watcher.check(engine)
    assert len(sent) == 1 and "999" in sent[0][1]["text"] and sent[0][1]["chat_id"] == "42"


# ---- records ----

def test_records_trips_and_csv(client, crew, engine):
    plan = crew.post("/api/route", json={"area": "george-town", "pick": "all"}).json
    for stop in plan["stops"][:6]:
        crew.post("/api/collect", json={"bin_id": stop["id"], "trip": plan["trip"]})
    crew.post("/api/route", json={"area": "ipoh", "pick": "all"})           # planned, never driven
    engine.time = storage.now()
    r = client.get("/api/records?days=7").json
    assert r["totals"]["emptied"] == 6 and {x["by"] for x in r["rows"]} == {"ali"}
    assert [(t["emptied"], t["stops"]) for t in r["trips"]] == [(6, 12)]
    assert r["totals"]["km"] == pytest.approx(plan["km"] / 2, abs=0.1)      # half of the stops
    assert client.get("/api/records?area=ipoh").json["totals"]["emptied"] == 0
    table = list(csv.DictReader(io.StringIO(client.get("/api/records.csv").text.lstrip("\ufeff"))))
    assert len(table) == 6 and table[0]["by"] == "ali" and table[0]["source"] == "simulated"


# ---- round times ----

def test_round_times(client, engine):
    r = client.post("/api/timetable", json={"hours": [19, 7]}).json
    old = engine.metrics["impact"]["policies"]
    assert r["hours"] == [7, 19] and r["smart"] == old["smart"] and r["fixed"] == old["fixed2"]
    for bad in ([], [24], [1, 2, 3, 4, 5], "x", None):
        assert client.post("/api/timetable", json={"hours": bad}).status_code == 400


def test_suggested_times(trained):
    best = trained[1]["best_rounds"]
    assert len(best["1"]["hours"]) == 1 and len(best["2"]["hours"]) == 2
    assert best["1"]["smart"]["overflow_hours"] < trained[1]["impact"]["policies"]["fixed"]["overflow_hours"]


# ---- questions (the test clock says 15:30) ----

@pytest.mark.parametrize("text, lang, area, ahead, part", [
    ("Which bins in George Town are full tonight?", "en", "george-town", 6, "around 21:00"),
    ("Tong mana di George Town penuh malam ini?", "ms", "george-town", 6, "sekitar 21:00"),
    ("which bin first in KL", "en", "kuala-lumpur", 0, "Start with"),
    ("how full is gurney drive", "en", "george-town", 0, "Gurney Drive is"),
    ("BIN011 at 8pm", "en", "george-town", 4, "around 20:00"),
    ("full in 6 hours in jb", "en", "johor-bahru", 6, "21:30"),
    ("bila chowrasta maket penuh", "ms", "george-town", 0, "Chowrasta Market"),
    ("Kawasan mana paling teruk?", "ms", None, 0, "paling banyak tong penuh"),
    ("which bins are full tomorrow morning in penang", "en", None, 16, "in Penang"),
    ("plan a route in Kuching", "en", "kuching", 0, "Plan my route"),
])
def test_questions(engine, text, lang, area, ahead, part):
    a = questions.answer(engine, text, lang)
    assert part in a["text"] and a["ahead"] == ahead
    if area:
        assert a["area"] == area


def test_answers_match_the_map(engine):
    bins = [b for b in engine.map()["bins"] if b["area"] == "ipoh"]
    a = questions.answer(engine, "which bins are full in ipoh")
    assert set(a["bins"]) == {b["id"] for b in bins if b["status"] == "full"}
    assert questions.answer(engine, "which bins are full", area="ipoh")["bins"] == a["bins"]


def test_unknown_questions_say_so(client):
    a = client.post("/api/ask", json={"text": "what is the meaning of life"}).json
    assert "did not understand" in a["text"] and a["examples"]
    assert "24 hours" in client.post("/api/ask", json={"text": "full in 40 hours"}).json["text"]
    assert client.post("/api/ask", json={"text": "x" * 5000}).status_code == 200
