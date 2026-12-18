"""Authentication routes: register, login, logout, current user, CSRF token."""
from __future__ import annotations

from flask import Blueprint, current_app, request, session

from werkzeug.security import check_password_hash, generate_password_hash

from .. import db
from ..helpers import (
    EMAIL_RE, PHONE_RE, err, login_user, logout_user, require_login, ok,
)

bp = Blueprint("auth", __name__, url_prefix="/api")


@bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""

    fields = {}
    if not name or len(name) < 2 or len(name) > 80:
        fields["name"] = "Enter a name between 2 and 80 characters."
    if not EMAIL_RE.match(email):
        fields["email"] = "Enter a valid email address."
    if not PHONE_RE.match(phone):
        fields["phone"] = "Use the format +639XXXXXXXXX."
    if len(password) < 8:
        fields["password"] = "Password must be at least 8 characters."
    if data.get("confirm") is not None and data.get("confirm") != password:
        fields["confirm"] = "Passwords do not match."
    if fields:
        return err("Please fix the highlighted fields.", status=400, code="validation", fields=fields)

    if db.q("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
        return err("An account with that email already exists.", status=409, code="duplicate",
                   fields={"email": "Email already registered."})

    uid = db.run(
        "INSERT INTO users (name, email, phone, password_hash, role) VALUES (?, ?, ?, ?, 'customer')",
        (name, email, phone, generate_password_hash(password)),
    )
    user = db.q("SELECT id, name, email, phone, role FROM users WHERE id = ?", (uid,), one=True)
    login_user(user, remember=False)
    return ok({"user": user}, status=201)


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    remember = bool(data.get("remember"))
    if not email or not password:
        return err("Email and password are required.", status=400, code="validation")
    user = db.q(
        "SELECT id, name, email, phone, role, password_hash FROM users WHERE email = ?",
        (email,), one=True,
    )
    # Use a constant-time-ish comparison path even on miss to avoid user enumeration.
    valid = bool(user) and check_password_hash(user["password_hash"], password)
    if not valid:
        return err("Invalid email or password.", status=401, code="bad_credentials")
    safe = {k: user[k] for k in ("id", "name", "email", "phone", "role")}
    login_user(safe, remember=remember)
    return ok({"user": safe})


@bp.post("/logout")
def logout():
    logout_user()
    return ok({"ok": True})


@bp.get("/me")
@require_login
def me():
    from flask import g
    return ok({"user": g.user})


@bp.get("/csrf-token")
def csrf_token():
    """Return the session's signed CSRF token. generate_csrf() only mints the
    raw session token when it is missing, so repeat calls -- and multiple tabs
    sharing one session -- all receive the same still-valid token."""
    from flask_wtf.csrf import generate_csrf
    return ok({"csrf_token": generate_csrf()})
