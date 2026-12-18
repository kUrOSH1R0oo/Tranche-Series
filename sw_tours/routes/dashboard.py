"""Director dashboard totals."""
from __future__ import annotations

from flask import Blueprint, g

from .. import db
from ..helpers import ok, require_role, sweep_expired

bp = Blueprint("dashboard", __name__, url_prefix="/api")


@bp.get("/dashboard")
@require_role("director")
def dashboard():
    sweep_expired()
    totals = {}
    totals["total_bookings"] = db.q("SELECT COUNT(*) AS c FROM bookings", one=True)["c"]
    totals["pending"] = db.q(
        "SELECT COUNT(*) AS c FROM bookings WHERE status = 'Pending'", one=True)["c"]
    totals["confirmed"] = db.q(
        "SELECT COUNT(*) AS c FROM bookings WHERE status = 'Confirmed'", one=True)["c"]
    totals["cancelled"] = db.q(
        "SELECT COUNT(*) AS c FROM bookings WHERE status = 'Cancelled'", one=True)["c"]
    # Active packages: have at least one future active departure.
    totals["active_packages"] = db.q(
        "SELECT COUNT(DISTINCT d.package_id) AS c FROM departures d "
        "JOIN packages p ON p.id = d.package_id "
        "WHERE d.active = 1 AND p.active = 1 AND d.date >= ?",
        (db.today(),), one=True)["c"]
    # Revenue = sum over paid, non-cancelled bookings of qty * unit_price.
    revenue = db.q(
        "SELECT COALESCE(SUM(quantity * unit_price), 0) AS r FROM bookings "
        "WHERE payment_status = 'Paid' AND status != 'Cancelled'",
        one=True)["r"]
    totals["revenue"] = revenue
    return ok({"totals": totals})
