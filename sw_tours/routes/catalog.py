"""Catalog routes: packages and departures.

Public read access for customers; create/edit/delete is Director only.
"""
from __future__ import annotations

from flask import Blueprint, request, g

from .. import db
from ..helpers import err, ok, require_role, valid_date
from .. import serializers as ser

bp = Blueprint("catalog", __name__, url_prefix="/api")


# --------------------------------------------------------------------------- #
# Packages -- public read.
# --------------------------------------------------------------------------- #
@bp.get("/packages")
def list_packages():
    only_active = request.args.get("active") != "0"
    sql = "SELECT * FROM packages"
    if only_active:
        sql += " WHERE active = 1"
    sql += " ORDER BY id"
    rows = db.q(sql)
    return ok({"packages": [ser.package(r) for r in rows]})


@bp.get("/packages/<pkg_id>")
def get_package(pkg_id):
    p = db.q("SELECT * FROM packages WHERE id = ?", (pkg_id,), one=True)
    if not p:
        return err("Package not found.", status=404, code="not_found")
    return ok({"package": ser.package(p)})


# --------------------------------------------------------------------------- #
# Departures -- public read.
# --------------------------------------------------------------------------- #
@bp.get("/packages/<pkg_id>/departures")
def list_departures(pkg_id):
    p = db.q("SELECT * FROM packages WHERE id = ?", (pkg_id,), one=True)
    if not p:
        return err("Package not found.", status=404, code="not_found")
    future_only = request.args.get("all") != "1"
    sql = "SELECT * FROM departures WHERE package_id = ?"
    args: list = [pkg_id]
    if future_only:
        sql += " AND date >= ?"
        args.append(db.today())
    sql += " ORDER BY date"
    rows = db.q(sql, tuple(args))
    return ok({"departures": [ser.departure(r) for r in rows]})


@bp.get("/departures")
def list_all_departures():
    future_only = request.args.get("all") != "1"
    sql = "SELECT * FROM departures"
    if future_only:
        sql += " WHERE date >= ?"
        rows = db.q(sql, (db.today(),))
    else:
        rows = db.q(sql)
    rows.sort(key=lambda r: r["date"])
    return ok({"departures": [ser.departure(r) for r in rows]})


@bp.get("/departures/<int:dep_id>")
def get_departure(dep_id):
    d = db.q("SELECT * FROM departures WHERE id = ?", (dep_id,), one=True)
    if not d:
        return err("Departure not found.", status=404, code="not_found")
    return ok({"departure": ser.departure(d)})


# --------------------------------------------------------------------------- #
# Packages -- Director CRUD.
# --------------------------------------------------------------------------- #
def _validate_package(data, *, existing=None):
    fields = {}
    name = (data.get("name") or "").strip()
    desc = (data.get("desc") or data.get("description") or "").strip()
    price = data.get("price")
    days = data.get("days")
    img = (data.get("img") or "").strip()
    stops = (data.get("stops") or "").strip()
    if not name or len(name) < 2:
        fields["name"] = "Name is required."
    try:
        price = int(price)
        if price < 0:
            fields["price"] = "Price must be 0 or more."
    except (TypeError, ValueError):
        fields["price"] = "Price must be a whole number."
    try:
        days = int(days)
        if days < 1:
            fields["days"] = "Days must be at least 1."
    except (TypeError, ValueError):
        fields["days"] = "Days must be a whole number."
    if not img:
        img = "assets/img/home/hero-bg.webp"
    return fields, {"name": name, "description": desc, "price": price,
                    "days": days, "image": img, "stops": stops}


@bp.post("/packages")
@require_role("director")
def create_package():
    data = request.get_json(silent=True) or {}
    fields, clean = _validate_package(data)
    # New package id: use the name (matches existing nation-name convention)
    # unless one is supplied. Reject duplicates.
    pid = (data.get("id") or clean["name"]).strip()
    if not pid:
        fields["id"] = "Package id is required."
    if db.q("SELECT 1 FROM packages WHERE id = ?", (pid,), one=True):
        fields["id"] = "A package with that id already exists."
    if fields:
        return err("Please fix the highlighted fields.", status=400, code="validation", fields=fields)
    db.run(
        "INSERT INTO packages (id, name, days, price, description, image, stops, active) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
        (pid, clean["name"], clean["days"], clean["price"], clean["description"],
         clean["image"], clean["stops"]),
    )
    p = db.q("SELECT * FROM packages WHERE id = ?", (pid,), one=True)
    return ok({"package": ser.package(p)}, status=201)


@bp.put("/packages/<pkg_id>")
@require_role("director")
def update_package(pkg_id):
    p = db.q("SELECT * FROM packages WHERE id = ?", (pkg_id,), one=True)
    if not p:
        return err("Package not found.", status=404, code="not_found")
    data = request.get_json(silent=True) or {}
    fields, clean = _validate_package(data, existing=p)
    active = data.get("active")
    if active is not None and str(active) not in ("0", "1"):
        fields["active"] = "Active must be 0 or 1."
    if fields:
        return err("Please fix the highlighted fields.", status=400, code="validation", fields=fields)
    db.run(
        "UPDATE packages SET name = ?, days = ?, price = ?, description = ?, "
        "image = ?, stops = ?, active = ? WHERE id = ?",
        (clean["name"], clean["days"], clean["price"], clean["description"],
         clean["image"], clean["stops"],
         int(active) if active is not None else p["active"], pkg_id),
    )
    p = db.q("SELECT * FROM packages WHERE id = ?", (pkg_id,), one=True)
    return ok({"package": ser.package(p)})


@bp.delete("/packages/<pkg_id>")
@require_role("director")
def delete_package(pkg_id):
    """Deactivate, never hard-delete, if the package has any booking history."""
    p = db.q("SELECT * FROM packages WHERE id = ?", (pkg_id,), one=True)
    if not p:
        return err("Package not found.", status=404, code="not_found")
    has_history = db.q(
        "SELECT 1 FROM bookings b JOIN departures d ON d.id = b.departure_id "
        "WHERE d.package_id = ? LIMIT 1",
        (pkg_id,), one=True,
    )
    if has_history:
        db.run("UPDATE packages SET active = 0 WHERE id = ?", (pkg_id,))
        return ok({"deactivated": True, "package": ser.package(
            db.q("SELECT * FROM packages WHERE id = ?", (pkg_id,), one=True))})
    # No history: also deactivate its departures and remove them, then the pkg.
    conn = db.txn()
    try:
        conn.execute("DELETE FROM departures WHERE package_id = ?", (pkg_id,))
        conn.execute("DELETE FROM packages WHERE id = ?", (pkg_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return ok({"deleted": True})


# --------------------------------------------------------------------------- #
# Departures -- Director CRUD.
# --------------------------------------------------------------------------- #
def _validate_departure(data, existing=None):
    fields = {}
    pkg = (data.get("pkg") or data.get("package_id")
           or (existing["package_id"] if existing else ""))
    if not isinstance(pkg, str):
        pkg = str(pkg)
    pkg = pkg.strip()
    date = (data.get("date") or "").strip() if isinstance(data.get("date"), str) else ""
    slots = data.get("slots")
    if not pkg or not db.q("SELECT 1 FROM packages WHERE id = ?", (pkg,), one=True):
        fields["pkg"] = "Choose a valid package."
    if not valid_date(date):
        fields["date"] = "Date must be a real calendar date (YYYY-MM-DD)."
    elif existing is None and date < db.today():
        # New departures must be in the future; edits may keep an existing date.
        fields["date"] = "Date cannot be in the past."
    try:
        slots = int(slots)
        if slots < 0:
            fields["slots"] = "Slots cannot be negative."
    except (TypeError, ValueError):
        fields["slots"] = "Slots must be a whole number."
    return fields, {"package_id": pkg, "date": date, "available_slots": slots}


@bp.post("/departures")
@require_role("director")
def create_departure():
    data = request.get_json(silent=True) or {}
    fields, clean = _validate_departure(data)
    if fields:
        return err("Please fix the highlighted fields.", status=400, code="validation", fields=fields)
    dep_id = db.run(
        "INSERT INTO departures (package_id, date, available_slots, active) "
        "VALUES (?, ?, ?, 1)",
        (clean["package_id"], clean["date"], clean["available_slots"]),
    )
    d = db.q("SELECT * FROM departures WHERE id = ?", (dep_id,), one=True)
    return ok({"departure": ser.departure(d)}, status=201)


@bp.put("/departures/<int:dep_id>")
@require_role("director")
def update_departure(dep_id):
    d = db.q("SELECT * FROM departures WHERE id = ?", (dep_id,), one=True)
    if not d:
        return err("Departure not found.", status=404, code="not_found")
    data = request.get_json(silent=True) or {}
    fields, clean = _validate_departure(data, existing=d)
    active = data.get("active")
    if active is not None and str(active) not in ("0", "1"):
        fields["active"] = "Active must be 0 or 1."
    if fields:
        return err("Please fix the highlighted fields.", status=400, code="validation", fields=fields)
    db.run(
        "UPDATE departures SET package_id = ?, date = ?, available_slots = ?, active = ? "
        "WHERE id = ?",
        (clean["package_id"], clean["date"], clean["available_slots"],
         int(active) if active is not None else d["active"], dep_id),
    )
    d = db.q("SELECT * FROM departures WHERE id = ?", (dep_id,), one=True)
    return ok({"departure": ser.departure(d)})


@bp.delete("/departures/<int:dep_id>")
@require_role("director")
def delete_departure(dep_id):
    d = db.q("SELECT * FROM departures WHERE id = ?", (dep_id,), one=True)
    if not d:
        return err("Departure not found.", status=404, code="not_found")
    has_history = db.q("SELECT 1 FROM bookings WHERE departure_id = ? LIMIT 1", (dep_id,), one=True)
    if has_history:
        db.run("UPDATE departures SET active = 0 WHERE id = ?", (dep_id,))
        return ok({"deactivated": True, "departure": ser.departure(
            db.q("SELECT * FROM departures WHERE id = ?", (dep_id,), one=True))})
    db.run("DELETE FROM departures WHERE id = ?", (dep_id,))
    return ok({"deleted": True})
