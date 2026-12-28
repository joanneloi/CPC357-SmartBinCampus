"""BIN001: reading ThingSpeak, collection cycles, forecast and schedule."""

from datetime import timedelta

import requests

from fake_thingspeak import feeds
from SmartBin_Web import live, storage
from SmartBin_Web.analytics import forecast, parse, segment
from SmartBin_Web.schedule import build_schedule


def rows(levels, start, step=20):
    return [{"id": i, "t": start + timedelta(seconds=step * i), "fill": v, "valid": v is not None}
            for i, v in enumerate(levels)]


def test_report_example_gives_two_minutes(ago):
    _, cycle, pending = segment(rows([20, 30, 40, 50, 60], ago(100)))
    p = forecast(cycle, pending)
    assert round(p["rate"]) == 30 and round(p["eta"], 1) == 1.0 and p["priority"] == "High"


def test_collection_needs_three_low_readings(ago):
    events, cycle, _ = segment(rows([80, 82, 85, 10, 11, 10, 15], ago(200)))
    assert len(events) == 1 and round(events[0]["before"]) == 82
    assert [r["fill"] for r in cycle] == [10, 11, 10, 15]
    assert segment(rows([80, 82, 85, 10, 60, 61], ago(200)))[0] == []       # only a hand in the way


def test_invalid_reading_is_not_an_empty_bin():
    bad = {"created_at": "2026-12-28T01:00:00Z", "entry_id": 1, "field2": "0", "field3": "0", "field4": "1"}
    assert parse([bad])[0]["fill"] is None


def test_states_of_the_board(feed):
    for scenario, kind, text in (("normal", "live", "Live"), ("lid", "warning", "Lid open"),
                                 ("offline", "error", "offline"), ("invalid", "error", "Sensor failure")):
        feed(feeds(scenario))
        page = live.page("", wait=5)
        assert page["kind"] == kind and text in page["message"], scenario
        assert page["live"] == (kind == "live")


def test_offline_board_reports_lid_state(feed):
    records = feeds("offline")
    for record in records[-6:]:
        record["field7"] = "1"
    feed(records)

    page = live.page("", wait=5)

    assert page["kind"] == "error"
    assert "Device offline" in page["message"]
    assert "last report says the lid is open" in page["message"]


def test_cloud_error_keeps_old_data_and_hides_the_key(feed):
    feed(feeds())
    live.page("", wait=5)
    feed(error=requests.ConnectionError("https://host/?api_key=SECRET"))
    page = live.page("", wait=5)
    assert page["kind"] == "error" and page["readings"] and "SECRET" not in str(page)


def test_readings_are_kept_for_longer_periods(engine, feed, ago):
    feed(feeds(count=300))
    live.page("", wait=5)
    feed(feeds())                                       # the same records again are not stored twice
    live.page("", wait=5)
    with storage.database() as db:
        assert db.execute("SELECT COUNT(*) AS n FROM readings").fetchone()["n"] == 300
    day = live.long_history("BIN001", 1)["readings"]
    assert 19 <= len(day) <= 22 and all(0 <= v <= 100 for _, v in day)


def test_another_channel_starts_a_new_history(engine, feed):
    feed(feeds(count=50))
    live.page("", wait=5)
    feed([{**r, "entry_id": i + 1} for i, r in enumerate(feeds(count=20))])
    live.page("", wait=5)
    assert storage.last_entry("BIN001") == 20


def test_sensor_and_cleaner_both_complete_a_round(engine, ago):
    now = storage.now()
    level = rows([50] * 60, ago(1190))
    plain = build_schedule("Lab: every 10 min", level, now=now)
    due = next(r for r in plain if r["status"] == "Overdue")
    seen = build_schedule("Lab: every 10 min", level, now=now, events=[{"time": due["time"]}])
    assert next(r for r in seen if r["time"] == due["time"])["status"] == "Completed"
    storage.add_collection("BIN001", 50, due["time"])
    confirmed = build_schedule("Lab: every 10 min", level, now=now)
    assert next(r for r in confirmed if r["time"] == due["time"])["reason"].startswith("Collection confirmed")
