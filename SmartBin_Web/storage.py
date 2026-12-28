"""
The database (SQLite): collections, public reports, trips, notices, accounts,
bins added in the website, and the readings of the real bins.

The first start copies the records in collections.json, the file used by the
first version of the dashboard.
"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from SmartBin_Web.config import DATA, MYT, PACKAGE

OLD_LOG = PACKAGE / "collections.json"
KINDS = ("overflow", "smell", "litter", "damaged", "fire")
FIXED_BY_COLLECTION = ("overflow", "smell", "litter")

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
    id INTEGER PRIMARY KEY, bin_id TEXT NOT NULL, collected_at TEXT NOT NULL,
    fill_before REAL);
CREATE INDEX IF NOT EXISTS collections_bin ON collections (bin_id, collected_at);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY, bin_id TEXT NOT NULL, kind TEXT NOT NULL, note TEXT,
    created_at TEXT NOT NULL, closed_at TEXT, closed_by INTEGER);
CREATE INDEX IF NOT EXISTS reports_bin ON reports (bin_id, closed_at);
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY, area TEXT NOT NULL, username TEXT, created_at TEXT NOT NULL,
    stops INTEGER NOT NULL, km REAL NOT NULL, all_km REAL NOT NULL, minutes REAL NOT NULL);
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY, bin_id TEXT NOT NULL, kind TEXT NOT NULL, facts TEXT NOT NULL,
    created_at TEXT NOT NULL, ended_at TEXT);
CREATE INDEX IF NOT EXISTS notices_open ON notices (ended_at, id);
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY COLLATE NOCASE, password TEXT NOT NULL, role TEXT NOT NULL,
    created_at TEXT NOT NULL, last_notice INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS bin_changes (id TEXT PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS area_changes (id TEXT PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS readings (
    bin_id TEXT NOT NULL, entry_id INTEGER NOT NULL, at TEXT NOT NULL, fill REAL,
    PRIMARY KEY (bin_id, entry_id)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS readings_time ON readings (bin_id, at);
"""
# columns added after the first version of the table
LATER = (("collections", "username", "TEXT"), ("collections", "trip_id", "INTEGER"))

_lock = threading.Lock()
_ready = set()                      # database files whose tables were checked


def now():
    return datetime.now(timezone.utc)


def to_utc(value):
    """Accept a datetime or ISO text; times without a zone are Malaysian."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=MYT)
    return value.astimezone(timezone.utc)


def _connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def _prepare(path):
    """Make the tables, or bring a database of an older version up to date."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = not path.exists()
    db = _connect(path)
    with db:
        db.executescript(SCHEMA)
        for table, column, kind in LATER:
            if column not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        if fresh:
            _import_old_log(db)
    db.close()


@contextmanager
def database():
    path = DATA / "smartbin.db"
    with _lock:                     # two pages may ask for a new database at once
        if path not in _ready or not path.exists():
            _prepare(path)
            _ready.add(path)
    db = _connect(path)
    try:
        with db:
            yield db
    finally:
        db.close()


def _import_old_log(db):
    try:
        items = json.loads(OLD_LOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for item in items:
        if isinstance(item, str):                   # the oldest format: time only
            item = {"collected_at": item}
        try:
            row = (item.get("bin_id", "BIN001"), to_utc(item["collected_at"]).isoformat(),
                   item.get("fill_before"))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        db.execute("INSERT INTO collections (bin_id, collected_at, fill_before) VALUES (?,?,?)", row)


# ---- collections ---------------------------------------------------------------

def add_collection(bin_id, fill_before=None, at=None, username=None, trip_id=None):
    """Save one collection and close the reports it solves. Returns its id."""
    at = to_utc(at or now()).isoformat()
    fill = None if fill_before is None else round(float(fill_before), 1)
    with database() as db:
        new = db.execute("INSERT INTO collections (bin_id, collected_at, fill_before, username, trip_id) "
                         "VALUES (?,?,?,?,?)", (bin_id, at, fill, username, trip_id)).lastrowid
        marks = ",".join("?" * len(FIXED_BY_COLLECTION))
        db.execute(f"UPDATE reports SET closed_at=?, closed_by=? WHERE bin_id=? AND closed_at IS NULL "
                   f"AND kind IN ({marks})", (at, new, bin_id, *FIXED_BY_COLLECTION))
    return new


def undo_collection(collection_id, within=timedelta(minutes=10)):
    """Remove a collection marked by mistake and reopen its reports."""
    with database() as db:
        row = db.execute("SELECT * FROM collections WHERE id=?", (collection_id,)).fetchone()
        if row is None or now() - to_utc(row["collected_at"]) > within:
            return False
        db.execute("DELETE FROM collections WHERE id=?", (collection_id,))
        db.execute("UPDATE reports SET closed_at=NULL, closed_by=NULL WHERE closed_by=?",
                   (collection_id,))
    return True


def collections(bin_id=None, since=None):
    """Oldest first: dictionaries with bin_id, collected_at (UTC) and fill_before."""
    sql, args = "SELECT * FROM collections WHERE 1=1", []
    if bin_id:
        sql, args = sql + " AND bin_id=?", args + [bin_id]
    if since:
        sql, args = sql + " AND collected_at>=?", args + [to_utc(since).isoformat()]
    with database() as db:
        rows = db.execute(sql + " ORDER BY collected_at", args).fetchall()
    return [{**dict(r), "collected_at": to_utc(r["collected_at"])} for r in rows]


# ---- public reports --------------------------------------------------------------

def add_report(bin_id, kind, note=""):
    if kind not in KINDS:
        raise ValueError("unknown kind of report")
    note = " ".join(str(note or "").split())[:200]
    with database() as db:
        return db.execute("INSERT INTO reports (bin_id, kind, note, created_at) VALUES (?,?,?,?)",
                          (bin_id, kind, note, now().isoformat())).lastrowid


def open_reports():
    with database() as db:
        rows = db.execute("SELECT id, bin_id, kind, note, created_at FROM reports "
                          "WHERE closed_at IS NULL ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def close_report(report_id):
    with database() as db:
        return db.execute("UPDATE reports SET closed_at=? WHERE id=? AND closed_at IS NULL",
                          (now().isoformat(), report_id)).rowcount == 1


# ---- trips --------------------------------------------------------------------------

def add_trip(area, username, stops, km, all_km, minutes):
    with database() as db:
        return db.execute("INSERT INTO trips (area, username, created_at, stops, km, all_km, minutes) "
                          "VALUES (?,?,?,?,?,?,?)",
                          (area, username, now().isoformat(), stops, km, all_km, minutes)).lastrowid


def trips(since=None):
    """Trips on which at least one bin was emptied, newest first."""
    with database() as db:
        rows = db.execute(
            "SELECT t.*, COUNT(c.id) AS emptied FROM trips t JOIN collections c ON c.trip_id = t.id "
            "WHERE t.created_at >= ? GROUP BY t.id ORDER BY t.created_at DESC",
            (to_utc(since).isoformat() if since else "",)).fetchall()
    return [dict(r) for r in rows]


# ---- notices ------------------------------------------------------------------------

def sync_notices(active):
    """
    active maps (bin_id, kind) to facts. New problems become notices, problems
    that are gone are ended. Returns the new notices.
    """
    at, new = now().isoformat(), []
    with database() as db:
        known = {(r["bin_id"], r["kind"]): r["id"] for r in
                 db.execute("SELECT id, bin_id, kind FROM notices WHERE ended_at IS NULL")}
        for key in known.keys() - active.keys():
            db.execute("UPDATE notices SET ended_at=? WHERE id=?", (at, known[key]))
        for key in active.keys() - known.keys():
            i = db.execute("INSERT INTO notices (bin_id, kind, facts, created_at) VALUES (?,?,?,?)",
                           (*key, json.dumps(active[key]), at)).lastrowid
            new.append({"id": i, "bin_id": key[0], "kind": key[1], "facts": active[key], "created_at": at})
    return new


def open_notices(limit=60):
    with database() as db:
        rows = db.execute("SELECT id, bin_id, kind, facts, created_at FROM notices "
                          "WHERE ended_at IS NULL ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "facts": json.loads(r["facts"])} for r in rows]


# ---- accounts -------------------------------------------------------------------------

def users():
    with database() as db:
        return [dict(r) for r in db.execute("SELECT username, role, created_at FROM users ORDER BY username")]


def user(username):
    with database() as db:
        row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    return dict(row) if row else None


def save_user(username, password_hash, role):
    with database() as db:
        db.execute("INSERT INTO users (username, password, role, created_at) VALUES (?,?,?,?) "
                   "ON CONFLICT (username) DO UPDATE SET password=excluded.password, role=excluded.role",
                   (username, password_hash, role, now().isoformat()))


def delete_user(username):
    with database() as db:
        return db.execute("DELETE FROM users WHERE username=?", (username,)).rowcount == 1


def seen_notices(username, last):
    with database() as db:
        db.execute("UPDATE users SET last_notice=MAX(last_notice, ?) WHERE username=?", (last, username))


# ---- bins and areas changed in the website -----------------------------------------------

def changes(table):
    """{id: data}, where data is None for something that was removed."""
    with database() as db:
        return {r["id"]: json.loads(r["data"]) if r["data"] else None
                for r in db.execute(f"SELECT id, data FROM {table}_changes")}


def save_change(table, key, data):
    with database() as db:
        db.execute(f"INSERT OR REPLACE INTO {table}_changes (id, data) VALUES (?,?)",
                   (key, json.dumps(data) if data is not None else None))


# ---- readings of real bins -----------------------------------------------------------------

def add_readings(bin_id, rows):
    """Keep readings for longer than the last few hours that ThingSpeak returns."""
    with database() as db:
        db.executemany("INSERT OR IGNORE INTO readings (bin_id, entry_id, at, fill) VALUES (?,?,?,?)",
                       [(bin_id, r["id"], r["t"].isoformat(), r["fill"]) for r in rows])


def clear_readings(bin_id):
    with database() as db:
        db.execute("DELETE FROM readings WHERE bin_id=?", (bin_id,))


def last_entry(bin_id):
    with database() as db:
        return db.execute("SELECT MAX(entry_id) AS n FROM readings WHERE bin_id=?", (bin_id,)).fetchone()["n"]


def readings(bin_id, since, step):
    """Average level in steps of `step` seconds: [(time, fill), ...]."""
    with database() as db:
        rows = db.execute(
            "SELECT CAST(strftime('%s', at) AS INTEGER) / ? AS slot, AVG(fill) AS fill FROM readings "
            "WHERE bin_id=? AND at>=? AND fill IS NOT NULL GROUP BY slot ORDER BY slot",
            (step, bin_id, to_utc(since).isoformat())).fetchall()
    return [(datetime.fromtimestamp(r["slot"] * step + step // 2, timezone.utc), r["fill"]) for r in rows]
