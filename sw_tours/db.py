"""Database access for Seven Winds.

All connections set PRAGMA foreign_keys = ON. Helper functions return plain
dicts so the route layer can serialise them straight to JSON.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import g, current_app

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
ROOT = Path(__file__).resolve().parent.parent


def configured_path() -> Path:
    """Resolve SW_DATABASE identically for the web app and the CLI tools:
    absolute paths win; relative paths anchor to the project root instead of
    the current working directory. Seeding from a different folder therefore
    always lands in the same file the running app reads."""
    cfg = os.environ.get("SW_DATABASE", "instance/sw_tours.db")
    return Path(cfg) if os.path.isabs(cfg) else ROOT / cfg


DEFAULT_DB = configured_path()


def db_path() -> Path:
    """Resolve the database file from the app config, falling back to default."""
    cfg = current_app.config.get("DATABASE") if current_app else None
    if cfg:
        return Path(cfg) if os.path.isabs(cfg) else ROOT / cfg
    return DEFAULT_DB


def _open(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def connect() -> sqlite3.Connection:
    """Open a row-factory connection (cached on Flask `g` for the request)."""
    if "db" not in g:
        g.db = _open(db_path())
    return g.db


def connect_direct(path: Path | str | None = None) -> sqlite3.Connection:
    """Open a standalone connection outside a Flask request (for CLIs/tests)."""
    return _open(Path(path) if path else DEFAULT_DB)


def close(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path: Path | None = None) -> None:
    """Create all tables from schema.sql on a fresh (or existing) database."""
    target = path or DEFAULT_DB
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


def init_app(app) -> None:
    app.teardown_appcontext(close)


# --------------------------------------------------------------------------- #
# Query helpers.
# --------------------------------------------------------------------------- #
def q(sql: str, args: tuple = (), *, one: bool = False):
    """Run a SELECT and return dicts (or one dict, or None)."""
    rows = connect().execute(sql, args).fetchall()
    if one:
        return dict(rows[0]) if rows else None
    return [dict(r) for r in rows]


def run(sql: str, args: tuple = (), *, commit: bool = True) -> int:
    """Run an INSERT/UPDATE/DELETE and return lastrowid/rowcount."""
    cur = connect().execute(sql, args)
    if commit:
        cur.connection.commit()
    return cur.lastrowid if cur.lastrowid else cur.rowcount


def txn():
    """Return the request's cached connection so a route can run multiple
    statements and commit/rollback as one transaction."""
    return connect()


# --------------------------------------------------------------------------- #
# Time helpers. Keep everything in UTC for the deadline countdown.
# --------------------------------------------------------------------------- #
def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utcnow().strftime("%Y-%m-%d %H:%M:%S")


def today() -> str:
    return utcnow().strftime("%Y-%m-%d")


def add_days(date_str: str, days: int) -> str:
    """Add days to a YYYY-MM-DD date, returning YYYY-MM-DD."""
    d = datetime.strptime(date_str, "%Y-%m-%d") + timedelta(days=days)
    return d.strftime("%Y-%m-%d")


def add_days_dt(dt: datetime, days: int) -> str:
    return (dt + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
