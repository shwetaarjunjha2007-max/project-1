"""SQLite storage: schema, connection handling, snapshot loading and change log."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sites (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT, budget REAL NOT NULL,
  start_date TEXT NOT NULL, deadline TEXT NOT NULL, total_worker_days REAL NOT NULL,
  daily_overhead REAL NOT NULL DEFAULT 0, delay_days INTEGER NOT NULL DEFAULT 0,
  required_skills TEXT NOT NULL, material_plan TEXT NOT NULL,
  opening_spent REAL NOT NULL DEFAULT 0,
  updated_at TEXT, updated_by TEXT, material_rate TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS workers (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, skills TEXT NOT NULL,
  daily_rate REAL NOT NULL, home_km TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
  updated_at TEXT, updated_by TEXT);
CREATE TABLE IF NOT EXISTS allocations (
  id INTEGER PRIMARY KEY, worker_id INTEGER NOT NULL, site_id INTEGER NOT NULL,
  from_date TEXT NOT NULL, to_date TEXT);
CREATE TABLE IF NOT EXISTS attendance (
  id INTEGER PRIMARY KEY, worker_id INTEGER NOT NULL, site_id INTEGER NOT NULL,
  date TEXT NOT NULL, hours REAL NOT NULL, wage REAL NOT NULL,
  updated_at TEXT, updated_by TEXT, UNIQUE(worker_id, date));
CREATE TABLE IF NOT EXISTS expenses (
  id INTEGER PRIMARY KEY, site_id INTEGER NOT NULL, item TEXT NOT NULL, qty REAL NOT NULL,
  unit_price REAL NOT NULL, amount REAL NOT NULL, date TEXT NOT NULL,
  updated_at TEXT, updated_by TEXT);
CREATE TABLE IF NOT EXISTS progress (
  id INTEGER PRIMARY KEY, site_id INTEGER NOT NULL, date TEXT NOT NULL,
  percent REAL NOT NULL, updated_at TEXT, updated_by TEXT);
CREATE TABLE IF NOT EXISTS materials (item TEXT PRIMARY KEY, unit TEXT NOT NULL, price REAL NOT NULL);
CREATE TABLE IF NOT EXISTS changelog (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, who TEXT NOT NULL, action TEXT NOT NULL,
  detail TEXT NOT NULL, site_id INTEGER);
CREATE TABLE IF NOT EXISTS synced_entries (client_id TEXT PRIMARY KEY);
"""


def now_iso():
    """Current local time, to the second."""
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connect(path, write=False):
    """Open a connection, commit on success and roll back on any error."""
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        if write:
            # Take the write lock early so two confirmations cannot interleave.
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_settings(conn):
    """All configurable rules as a dictionary."""
    rows = conn.execute("SELECT key, value FROM settings")
    return {r["key"]: json.loads(r["value"]) for r in rows}


def set_setting(conn, key, value):
    conn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps(value)))


def bump_version(conn):
    """Every write raises the data version so stale screens can be detected."""
    version = get_settings(conn).get("version", 0) + 1
    set_setting(conn, "version", version)
    return version


def log(conn, who, action, detail, site_id=None):
    conn.execute(
        "INSERT INTO changelog (at, who, action, detail, site_id) VALUES (?,?,?,?,?)",
        (now_iso(), who, action, detail, site_id),
    )


def _rows(conn, table, json_fields=()):
    """Read a whole table, decoding any JSON columns."""
    result = []
    for row in conn.execute(f"SELECT * FROM {table}"):  # table names are internal constants
        item = dict(row)
        for field in json_fields:
            item[field] = json.loads(item[field])
        result.append(item)
    return result


def snapshot(conn):
    """Load everything the calculation engine needs as plain Python data."""
    return {
        "settings": get_settings(conn),
        "sites": _rows(conn, "sites", ("required_skills", "material_plan", "material_rate")),
        "workers": _rows(conn, "workers", ("skills", "home_km")),
        "allocations": _rows(conn, "allocations"),
        "attendance": _rows(conn, "attendance"),
        "expenses": _rows(conn, "expenses"),
        "progress": _rows(conn, "progress"),
        "materials": _rows(conn, "materials"),
    }
