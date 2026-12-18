"""Shared helpers: JSON responses, session/auth utilities, expiry sweep.

These are imported by every route module so error handling, login/role checks
and the expired-booking sweep behave consistently.
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import jsonify, session

from . import db

# Re-export time helpers so routes import everything from one place.
iso_now = db.iso_now
utcnow = db.utcnow
add_days_dt = db.add_days_dt

# --------------------------------------------------------------------------- #
# Validation patterns.
# --------------------------------------------------------------------------- #
PHONE_RE = re.compile(r"^\+639\d{9}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def ok(data=None, *, status: int = 200):
    """Success response. `data` may be a dict or list, or None for an empty 200."""
    return jsonify(data if data is not None else {"ok": True}), status


def err(message: str, *, status: int, code: str | None = None, fields: dict | None = None):
    """Consistent error envelope: {"error": {...}}."""
    body = {"error": {"message": message}}
    if code:
        body["error"]["code"] = code
    if fields:
        body["error"]["fields"] = fields
    return jsonify(body), status


# --------------------------------------------------------------------------- #
# Session helpers.
# --------------------------------------------------------------------------- #
def login_user(user_row: dict, *, remember: bool) -> None:
    # Flask-WTF stores its CSRF token in the session under 'csrf_token';
    # preserve it across the login so a token minted before login stays valid.
    csrf = session.get("csrf_token")
    session.clear()
    if csrf is not None:
        session["csrf_token"] = csrf
    # The cookie lifetime itself is applied by SessionInterface.get_expiration_time
    # in app.py: permanent + _remember -> REMEMBER_LIFETIME, otherwise session cookie.
    session.permanent = bool(remember)
    if remember:
        session["_remember"] = True
    session["uid"] = user_row["id"]
    session["role"] = user_row["role"]
    session["name"] = user_row["name"]


def logout_user() -> None:
    csrf = session.get("csrf_token")
    session.clear()
    if csrf is not None:
        session["csrf_token"] = csrf


def current_user() -> dict | None:
    """Return the logged-in user dict, or None. Also runs the expiry sweep so
    expired unpaid Pending bookings are cancelled and their slots returned."""
    uid = session.get("uid")
    if not uid:
        return None
    user = db.q("SELECT id, name, email, phone, role FROM users WHERE id = ?", (uid,), one=True)
    if not user:
        logout_user()
        return None
    # Sweep on every authenticated request that touches bookings-ish state.
    sweep_expired()
    return user


def require_login(fn):
    """Require a logged-in user; store it on g for the handler."""
    from flask import g

    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return err("You must be logged in.", status=401, code="unauthorized")
        g.user = user
        return fn(*args, **kwargs)
    return wrapper


def require_role(role: str):
    """Require a specific role (and login)."""
    from flask import g

    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                return err("You must be logged in.", status=401, code="unauthorized")
            if user["role"] != role:
                return err("Forbidden.", status=403, code="forbidden")
            g.user = user
            return fn(*args, **kwargs)
        return wrapper
    return deco


# --------------------------------------------------------------------------- #
# Expiry sweep: cancel expired unpaid Pending bookings and return slots.
# --------------------------------------------------------------------------- #
def sweep_expired() -> int:
    """Cancel every Pending, Unpaid booking whose deadline has passed, and
    return its slots to the departure. Returns the number cancelled. Runs
    inside one transaction so the slot return is atomic with the cancel. The
    cancel is guarded on status/deadline, so two workers sweeping at the same
    time (gunicorn threads/processes) cannot both return the same slots."""
    now = db.iso_now()
    conn = db.txn()
    cancelled = 0
    try:
        rows = conn.execute(
            "SELECT id, departure_id, quantity FROM bookings "
            "WHERE status = 'Pending' AND payment_status = 'Unpaid' AND deadline < ?",
            (now,),
        ).fetchall()
        for r in rows:
            # Rowcount 0 means another worker already cancelled this booking.
            cur = conn.execute(
                "UPDATE bookings SET status = 'Cancelled' WHERE id = ? "
                "AND status = 'Pending' AND payment_status = 'Unpaid' AND deadline < ?",
                (r["id"], now),
            )
            if cur.rowcount == 1:
                conn.execute(
                    "UPDATE departures SET available_slots = available_slots + ? "
                    "WHERE id = ?",
                    (r["quantity"], r["departure_id"]),
                )
                cancelled += 1
        conn.commit()
        return cancelled
    except Exception:
        conn.rollback()
        raise


# --------------------------------------------------------------------------- #
# Reference generators.
# --------------------------------------------------------------------------- #
def new_ref(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3).upper()}"


# --------------------------------------------------------------------------- #
# Date validation: strict YYYY-MM-DD, real calendar dates only.
# --------------------------------------------------------------------------- #
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def valid_date(value: str) -> bool:
    """True if `value` is a real calendar date in YYYY-MM-DD form."""
    if not isinstance(value, str) or not DATE_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def valid_birth_date(value: str) -> bool:
    """Birth dates must be real, and in the past."""
    if not valid_date(value):
        return False
    return value < db.today()
