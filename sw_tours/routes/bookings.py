"""Booking routes.

Customers can create, list, view and cancel their own bookings and manage
passengers on them. The Director can list all bookings and update status /
payment. All money math is done on the server; the browser never supplies a
price. Booking + slot deduction is one transaction.
"""
from __future__ import annotations

from flask import Blueprint, request, g

from .. import db
from ..helpers import (
    err, ok, require_login, require_role, sweep_expired, new_ref, iso_now,
    add_days_dt, valid_birth_date,
)
from .. import serializers as ser

bp = Blueprint("bookings", __name__, url_prefix="/api")


# --------------------------------------------------------------------------- #
# Helpers.
# --------------------------------------------------------------------------- #
def _owns(booking_row) -> bool:
    return booking_row and booking_row["user_id"] == g.user["id"]


def _can_pay(b) -> str | None:
    """Return an error message if the booking cannot be paid, else None."""
    if b["user_id"] != g.user["id"]:
        return "You can only pay for your own bookings."
    if b["status"] == "Cancelled":
        return "This booking has been cancelled."
    if b["payment_status"] == "Paid":
        return "This booking is already paid."
    if b["deadline"] < iso_now():
        return "The payment deadline has passed."
    return None


# --------------------------------------------------------------------------- #
# Customer: list own bookings.
# --------------------------------------------------------------------------- #
@bp.get("/bookings")
@require_login
def list_bookings():
    sweep_expired()
    if g.user["role"] == "director":
        rows = db.q(ser.BOOKING_SELECT + " ORDER BY b.created_at DESC")
    else:
        rows = db.q(ser.BOOKING_SELECT + " WHERE b.user_id = ? ORDER BY b.created_at DESC",
                    (g.user["id"],))
    return ok({"bookings": [ser.booking(r) for r in rows]})


@bp.get("/bookings/<ref>")
@require_login
def get_booking(ref):
    sweep_expired()
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    if g.user["role"] != "director" and not _owns(b):
        return err("Forbidden.", status=403, code="forbidden")
    pax = ser.list_passengers_for_booking(ref)
    return ok({"booking": ser.booking(b), "passengers": [ser.passenger(p) for p in pax]})


# --------------------------------------------------------------------------- #
# Customer: create a booking (atomic with slot deduction).
# --------------------------------------------------------------------------- #
@bp.post("/bookings")
@require_login
def create_booking():
    data = request.get_json(silent=True) or {}
    departure_id = data.get("departure_id") or data.get("dep")
    pax_list = data.get("passengers") or []

    # Resolve departure and package.
    d = db.q("SELECT * FROM departures WHERE id = ?", (departure_id,), one=True) if departure_id else None
    if not d:
        return err("Departure not found.", status=404, code="not_found",
                   fields={"departure_id": "Choose a departure."})
    if not d["active"]:
        return err("This departure is no longer available.", status=409, code="unavailable")
    pkg = db.q("SELECT * FROM packages WHERE id = ?", (d["package_id"],), one=True)
    if not pkg or not pkg["active"]:
        return err("This package is no longer available.", status=409, code="unavailable")

    # Quantity comes from the passenger list; the server counts them.
    if not isinstance(pax_list, list) or not pax_list:
        return err("Add at least one passenger.", status=400, code="validation",
                   fields={"passengers": "At least one passenger is required."})
    qty = len(pax_list)
    if qty < 1 or qty > 20:
        return err("A booking needs 1 to 20 travelers.", status=400, code="validation",
                   fields={"passengers": "Enter 1 to 20 travelers."})
    # Validate passenger rows.
    pax_fields = []
    clean_pax = []
    for i, p in enumerate(pax_list):
        row_err = {}
        name = (p.get("name") or "").strip() if isinstance(p, dict) else ""
        birth = (p.get("birth") or p.get("birth_date") or "").strip() if isinstance(p, dict) else ""
        if not name or len(name) < 2:
            row_err["name"] = "Name is required."
        if not valid_birth_date(birth):
            row_err["birth"] = "Birth date must be a real past date (YYYY-MM-DD)."
        pax_fields.append(row_err)
        clean_pax.append({"name": name, "birth": birth})
    if any(pax_fields):
        return err("Check passenger details.", status=400, code="validation",
                   fields={"passengers": pax_fields})

    # ---- Atomic booking + slot deduction. ----
    conn = db.txn()
    try:
        # Reserve the slots with one guarded statement: the WHERE clause is
        # re-evaluated against the latest committed row at write time, so two
        # racing requests can never both pass (rowcount 0 means "not enough").
        cur = conn.execute(
            "UPDATE departures SET available_slots = available_slots - ? "
            "WHERE id = ? AND active = 1 AND available_slots >= ?",
            (qty, d["id"], qty),
        )
        if cur.rowcount != 1:
            conn.rollback()
            d2 = db.q("SELECT available_slots FROM departures WHERE id = ?", (d["id"],), one=True)
            left = d2["available_slots"] if d2 else 0
            return err(f"Only {left} slot(s) left on this departure.", status=409,
                       code="no_slots")
        # The server takes the price from the package, never from the browser.
        unit_price = pkg["price"]
        ref = new_ref("SW")
        deadline = add_days_dt(db.utcnow(), 3)
        cur = conn.execute(
            "INSERT INTO bookings (reference, user_id, departure_id, quantity, "
            "unit_price, status, payment_status, deadline) "
            "VALUES (?, ?, ?, ?, ?, 'Pending', 'Unpaid', ?)",
            (ref, g.user["id"], d["id"], qty, unit_price, deadline),
        )
        bid = cur.lastrowid
        for p in clean_pax:
            conn.execute(
                "INSERT INTO passengers (booking_id, name, birth_date) VALUES (?, ?, ?)",
                (bid, p["name"], p["birth"]),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    b = ser.get_booking_by_ref(ref)
    pax = ser.list_passengers_for_booking(ref)
    return ok({"booking": ser.booking(b), "passengers": [ser.passenger(p) for p in pax]}, status=201)


# --------------------------------------------------------------------------- #
# Customer: cancel own booking (returns slots once).
# --------------------------------------------------------------------------- #
@bp.post("/bookings/<ref>/cancel")
@require_login
def cancel_booking(ref):
    sweep_expired()
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    if g.user["role"] != "director" and not _owns(b):
        return err("Forbidden.", status=403, code="forbidden")
    if b["status"] == "Cancelled":
        return err("This booking is already cancelled.", status=409, code="already_cancelled")
    # A paid booking may only be cancelled by the director (no real refunds).
    if b["payment_status"] == "Paid" and g.user["role"] != "director":
        return err("A paid booking can only be cancelled by staff. Contact us.",
                   status=403, code="paid_cancel_director_only")

    conn = db.txn()
    try:
        conn.execute("UPDATE bookings SET status = 'Cancelled' WHERE id = ?", (b["id"],))
        # Return slots once.
        conn.execute(
            "UPDATE departures SET available_slots = available_slots + ? WHERE id = ?",
            (b["quantity"], b["departure_id"]),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    b = ser.get_booking_by_ref(ref)
    return ok({"booking": ser.booking(b)})


# --------------------------------------------------------------------------- #
# Director: update status / payment on any booking.
# --------------------------------------------------------------------------- #
@bp.put("/bookings/<ref>")
@require_role("director")
def update_booking(ref):
    sweep_expired()
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    data = request.get_json(silent=True) or {}
    status = (data.get("status") or "").strip()
    payment = (data.get("payment") or data.get("paid") or "").strip()
    if status and status not in ("Pending", "Confirmed", "Cancelled"):
        return err("Invalid status.", status=400, code="validation",
                   fields={"status": "Choose Pending, Confirmed or Cancelled."})
    if payment and payment not in ("Unpaid", "Paid"):
        return err("Invalid payment status.", status=400, code="validation",
                   fields={"payment": "Choose Unpaid or Paid."})

    conn = db.txn()
    try:
        new_status = status or b["status"]
        new_payment = payment or b["payment_status"]
        # Slot accounting when toggling to/from Cancelled.
        if (new_status == "Cancelled") != (b["status"] == "Cancelled"):
            if new_status == "Cancelled":
                conn.execute(
                    "UPDATE departures SET available_slots = available_slots + ? WHERE id = ?",
                    (b["quantity"], b["departure_id"]),
                )
            else:
                # Restoring needs enough slots; guarded so a concurrent booking
                # cannot slip in between the check and the subtraction.
                cur = conn.execute(
                    "UPDATE departures SET available_slots = available_slots - ? "
                    "WHERE id = ? AND available_slots >= ?",
                    (b["quantity"], b["departure_id"], b["quantity"]),
                )
                if cur.rowcount != 1:
                    conn.rollback()
                    return err("Not enough slots to restore this booking.", status=409,
                               code="no_slots")
        conn.execute(
            "UPDATE bookings SET status = ?, payment_status = ? WHERE id = ?",
            (new_status, new_payment, b["id"]),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    b = ser.get_booking_by_ref(ref)
    return ok({"booking": ser.booking(b)})


# --------------------------------------------------------------------------- #
# Passengers: customer manages own; director manages any.
# --------------------------------------------------------------------------- #
@bp.get("/bookings/<ref>/passengers")
@require_login
def list_passengers(ref):
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    if g.user["role"] != "director" and not _owns(b):
        return err("Forbidden.", status=403, code="forbidden")
    return ok({"passengers": [ser.passenger(p) for p in ser.list_passengers_for_booking(ref)]})


@bp.post("/bookings/<ref>/passengers")
@require_login
def add_passenger(ref):
    """Add one passenger. Adjusts quantity + slots in one transaction.
    Not allowed on paid or cancelled bookings. Keeps at least... well, adding
    only increases, so the min-1 rule is about removal."""
    sweep_expired()
    b = ser.get_booking_by_ref(ref)
    if not b:
        return err("Booking not found.", status=404, code="not_found")
    if g.user["role"] != "director" and not _owns(b):
        return err("Forbidden.", status=403, code="forbidden")
    if b["status"] == "Cancelled":
        return err("Passengers cannot be added to a cancelled booking.", status=409,
                   code="cancelled")
    if b["payment_status"] == "Paid":
        return err("Passengers cannot be added to a paid booking.", status=409,
                   code="paid")
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    birth = (data.get("birth") or data.get("birth_date") or "").strip()
    if not name or len(name) < 2:
        return err("Name is required.", status=400, code="validation",
                   fields={"name": "Enter a full name."})
    if not valid_birth_date(birth):
        return err("Birth date must be a real past date (YYYY-MM-DD).", status=400,
                   code="validation", fields={"birth": "Enter a valid birth date."})
    if b["quantity"] >= 20:
        return err("A booking can have at most 20 travelers.", status=409, code="max_pax")

    conn = db.txn()
    try:
        # Guarded decrement: rowcount 0 means the departure has no slot left.
        cur = conn.execute(
            "UPDATE departures SET available_slots = available_slots - 1 "
            "WHERE id = ? AND available_slots >= 1",
            (b["departure_id"],),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return err("No slots are left on this departure.", status=409, code="no_slots")
        conn.execute(
            "INSERT INTO passengers (booking_id, name, birth_date) VALUES (?, ?, ?)",
            (b["id"], name, birth),
        )
        conn.execute("UPDATE bookings SET quantity = quantity + 1 WHERE id = ?", (b["id"],))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return ok({"passengers": [ser.passenger(p) for p in ser.list_passengers_for_booking(ref)]},
               status=201)


@bp.put("/passengers/<int:pax_id>")
@require_login
def edit_passenger(pax_id):
    """Edit a passenger's name/birth only (does not change quantity/slots)."""
    pax = db.q(
        ser.PASSENGER_SELECT + " WHERE p.id = ?", (pax_id,), one=True,
    )
    if not pax:
        return err("Passenger not found.", status=404, code="not_found")
    b = ser.get_booking_by_ref(pax["booking_reference"])
    if g.user["role"] != "director" and not _owns(b):
        return err("Forbidden.", status=403, code="forbidden")
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    birth = (data.get("birth") or data.get("birth_date") or "").strip()
    if not name or len(name) < 2:
        return err("Name is required.", status=400, code="validation",
                   fields={"name": "Enter a full name."})
    if not valid_birth_date(birth):
        return err("Birth date must be a real past date (YYYY-MM-DD).", status=400,
                   code="validation", fields={"birth": "Enter a valid birth date."})
    db.run("UPDATE passengers SET name = ?, birth_date = ? WHERE id = ?",
           (name, birth, pax_id))
    return ok({"passenger": ser.passenger(
        db.q(ser.PASSENGER_SELECT + " WHERE p.id = ?", (pax_id,), one=True))})


@bp.delete("/passengers/<int:pax_id>")
@require_login
def remove_passenger(pax_id):
    """Remove one passenger. Decrements quantity and returns one slot.
    Not allowed on paid or cancelled bookings; a booking keeps >= 1 passenger."""
    sweep_expired()
    pax = db.q(ser.PASSENGER_SELECT + " WHERE p.id = ?", (pax_id,), one=True)
    if not pax:
        return err("Passenger not found.", status=404, code="not_found")
    b = ser.get_booking_by_ref(pax["booking_reference"])
    if g.user["role"] != "director" and not _owns(b):
        return err("Forbidden.", status=403, code="forbidden")
    if b["status"] == "Cancelled":
        return err("Passengers cannot be removed from a cancelled booking.", status=409,
                   code="cancelled")
    if b["payment_status"] == "Paid":
        return err("Passengers cannot be removed from a paid booking.", status=409,
                   code="paid")
    if b["quantity"] <= 1:
        return err("A booking needs at least one passenger. Cancel the booking instead.",
                   status=409, code="min_pax")
    conn = db.txn()
    try:
        conn.execute("DELETE FROM passengers WHERE id = ?", (pax_id,))
        conn.execute("UPDATE bookings SET quantity = quantity - 1 WHERE id = ?", (b["id"],))
        conn.execute(
            "UPDATE departures SET available_slots = available_slots + 1 WHERE id = ?",
            (b["departure_id"],),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return ok({"ok": True})
