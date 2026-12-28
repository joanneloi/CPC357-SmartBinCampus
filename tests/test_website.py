"""Pages and API, from the crew's and the public's side."""

import json
import re
from datetime import timedelta
from pathlib import Path

from SmartBin_Web import storage
from SmartBin_Web.config import PACKAGE
from SmartBin_Web.registry import areas, bins


def get(client, bin_id):
    return next(b for b in client.get("/api/map").json["bins"] if b["id"] == bin_id)


def test_every_page_opens(client):
    for url in ("/", "/live", "/planning", "/planning?area=x", "/stickers?area=kuching", "/report/BIN020",
                "/qr/BIN020.svg", "/api/planning", "/api/planning?area=ipoh", "/api/live", "/api/live.csv",
                "/api/bin/BIN020/history"):
        assert client.get(url).status_code == 200, url
    for url in ("/report/BIN999", "/qr/x.svg", "/stickers?area=x", "/api/planning?area=x",
                "/api/bin/BIN001/history"):
        assert client.get(url).status_code == 404, url


def test_map_has_every_bin_with_a_colour_that_fits(client):
    data = client.get("/api/map").json
    assert len(data["bins"]) == len(bins()) and len(data["areas"]) == len(areas())
    for b in data["bins"]:
        if b["status"] == "full":
            assert b["fill"] >= 90
        elif b["status"] == "near":
            assert 60 <= b["fill"] < 90
        elif b["status"] == "clean":
            assert b["fill"] < 60
        if b["curve"]:
            assert len(b["curve"]) == 25 and b["curve"] == sorted(b["curve"])
        if b["early"] and b["late"]:
            assert b["early"] <= b["eta"] <= b["late"]


def test_emptying_turns_a_red_bin_green_and_undo_restores_it(client, engine):
    red = next(b for b in client.get("/api/map").json["bins"] if b["status"] == "full")
    engine.time += timedelta(seconds=30)
    storage_now, storage.now = storage.now, lambda: engine.time     # same clock for the database
    try:
        done = client.post("/api/collect", json={"bin_id": red["id"]}).json
        engine.time += timedelta(seconds=1)
        engine.changed()
        after = get(client, red["id"])
        assert after["status"] == "clean" and after["fill"] < 2 and after["score"] < red["score"]
        assert client.post("/api/collect/undo", json={"id": done["id"]}).status_code == 200
        assert get(client, red["id"])["status"] == "full"
        assert client.post("/api/collect/undo", json={"id": done["id"]}).status_code == 409
    finally:
        storage.now = storage_now


def test_public_reports_raise_priority_and_close_after_emptying(client):
    b = next(b for b in client.get("/api/map").json["bins"] if b["status"] == "clean" and b["fill"] > 5)
    post = lambda ip, kind: client.post("/api/report", json={"bin_id": b["id"], "kind": kind},  # noqa: E731
                                        environ_base={"REMOTE_ADDR": ip})
    assert post("10.0.0.1", "overflow").status_code == 201
    assert post("10.0.0.1", "overflow").status_code == 429              # one per minute from one phone
    assert post("10.0.0.2", "overflow").status_code == 201
    assert post("10.0.0.3", "damaged").status_code == 201
    assert post("10.0.0.4", "nonsense").status_code == 400
    now = get(client, b["id"])
    assert now["score"] > b["score"] and now["priority"] == "high"
    assert [a["code"] for a in now["alerts"] if a["code"] == "disagree"]    # the sensor says it is not full
    client.post("/api/collect", json={"bin_id": b["id"]})
    left = get(client, b["id"])["reports"]
    assert [r["kind"] for r in left] == ["damaged"]                     # emptying does not mend a lid
    assert client.post("/api/report/close", json={"id": left[0]["id"]}).status_code == 200


def test_route_request_is_checked(client):
    good = client.post("/api/route", json={"area": "george-town", "start": [5.42, 100.33], "pick": "all"})
    assert good.status_code == 200 and good.json["own_start"] and len(good.json["stops"]) == 12
    for bad in ({}, {"area": "x"}, {"area": "ipoh", "start": [51.5, 0]}, {"area": "ipoh", "start": "here"},
                {"area": "ipoh", "pick": "x"}, {"area": "ipoh", "vehicle": "x"}, {"area": "ipoh", "hours": "x"}):
        assert client.post("/api/route", json=bad).status_code == 400, bad


def test_other_websites_cannot_write(client):
    assert client.post("/api/collect", json={"bin_id": "BIN020"},
                       headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/collect", data="bin_id=BIN020").status_code == 400
    assert storage.collections("BIN020") == []


def test_both_languages_have_the_same_words():
    text = (PACKAGE / "static/js/i18n.js").read_text(encoding="utf-8")
    en, ms = (sorted(re.findall(r"(?:^\s*|, )(\w+): \"", part, re.M))
              for part in text.split("const MS = {"))
    assert len(en) > 90 and en == ms


def test_no_secret_is_in_the_repository():
    root = PACKAGE.parent
    ignored = (root / ".gitignore").read_text()
    assert "secrets.toml" in ignored and "setting.h" in ignored
    sketch = root / "arduino/SmartBin_ThingSpeak"
    assert "your ThingSpeak WRITE key" in (sketch / "setting.example.h").read_text()


def test_old_collection_log_is_imported(tmp_path, monkeypatch):
    log = tmp_path / "collections.json"
    log.write_text(json.dumps(["2026-12-20T01:00:00Z", {"bin_id": "BIN001", "fill_before": 80,
                               "collected_at": "2026-12-21T01:00:00+00:00"}, {"bad": 1}]))
    monkeypatch.setattr(storage, "OLD_LOG", log)
    monkeypatch.setattr(storage, "DATA", Path(tmp_path))
    assert [c["fill_before"] for c in storage.collections("BIN001")] == [None, 80]
