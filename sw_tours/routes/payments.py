"""Demo payment routes. No real money moves; method/result are labels only.

The server takes the amount from the booking, never from the browser. Only the
booking's owner can pay. A double click must not pay twice: we refuse if the
booking is already Paid, Cancelled, or past its deadline. Success marks the
booking Paid but leaves its status Pending until the Director confirms it.
"""
from __future__ import annotations

from flask import Blueprint, request, g

from .. import db
from ..helpers import err, ok, require_login, require_role, sweep_expired, new_ref, iso_now
from .. import serializers as ser

bp = Blueprint("payments", __name__, url_prefix="/api")

METHODS = ("GCash", "Card", "Bank transfer")
RESULTS = ("Success", "Failed")


def _cannot_pay(b) -> str | None:
    if b["user_id"] != g.user["id"]:
        return "You can only pay for your own bookings."
    if b["status"] == "Cancelled":
        return "This booking has been cancelled."
    if b["payment_status"] == "Paid":
        return "This booking is already paid."
    if b["deadline"] < iso_now():
        return "The payment deadline has passed."
    return None


@bp.post("/bookings/<ref>/pay")
@require_login
def pay(ref):
    sweep_expired()
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    reason = _cannot_pay(b)
    if reason:
        return err(reason, status=409, code="cannot_pay")

    data = request.get_json(silent=True) or {}
    method = (data.get("method") or "").strip()
    result = (data.get("result") or "").strip()
    if method not in METHODS:
        return err("Choose a payment method.", status=400, code="validation",
                   fields={"method": "Choose GCash, Card or Bank transfer."})
    if result not in RESULTS:
        return err("Choose a simulated result.", status=400, code="validation",
                   fields={"result": "Choose Success or Failed."})

    # Amount comes from the booking, computed on the server.
    amount = b["unit_price"] * b["quantity"]
    pay_ref = new_ref("PAY")

    conn = db.txn()
    try:
        if result == "Success":
            # One guarded statement defeats a double click: the WHERE clause is
            # re-evaluated against the latest committed row, so a concurrent
            # payment that marked the booking Paid makes our rowcount 0.
            cur = conn.execute(
                "UPDATE bookings SET payment_status = 'Paid' WHERE id = ? "
                "AND payment_status = 'Unpaid' AND status != 'Cancelled' "
                "AND deadline >= ?",
                (b["id"], iso_now()),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return err("This booking can no longer be paid.", status=409,
                           code="cannot_pay")
        else:
            # A failed attempt changes nothing; still refuse past-deadline or
            # cancelled bookings so the history stays meaningful.
            row = conn.execute(
                "SELECT payment_status, status, deadline FROM bookings WHERE id = ?",
                (b["id"],),
            ).fetchone()
            if (not row or row["payment_status"] == "Paid" or row["status"] == "Cancelled"
                    or row["deadline"] < iso_now()):
                conn.rollback()
                return err("This booking can no longer be paid.", status=409,
                           code="cannot_pay")

        conn.execute(
            "INSERT INTO payments (booking_id, reference, amount, method, result) "
            "VALUES (?, ?, ?, ?, ?)",
            (b["id"], pay_ref, amount, method, result),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    b = ser.get_booking_by_ref(ref)
    pay_row = db.q(ser.PAYMENT_SELECT + " WHERE pay.reference = ?", (pay_ref,), one=True)
    return ok({"booking": ser.booking(b), "payment": ser.payment(pay_row)}, status=201)


@bp.get("/bookings/<ref>/payments")
@require_login
def list_payments(ref):
    """Owner or Director can see a booking's payment history."""
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    if g.user["role"] != "director" and b["user_id"] != g.user["id"]:
        return err("Forbidden.", status=403, code="forbidden")
    rows = db.q(ser.PAYMENT_SELECT + " WHERE b.reference = ? ORDER BY pay.created_at DESC",
                (ref,))
    return ok({"payments": [ser.payment(p) for p in rows]})


@bp.get("/payments")
@require_role("director")
def all_payments():
    """Director-only global payment history."""
    rows = db.q(ser.PAYMENT_SELECT + " ORDER BY pay.created_at DESC")
    return ok({"payments": [ser.payment(p) for p in rows]})
