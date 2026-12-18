"""Serializers that return the object shapes the existing frontend expects.

The portal JS was written against the localStorage mock and reads these field
names: booking.id (reference), booking.pkg (package id = nation name),
booking.dep (departure id), booking.qty, booking.price (unit price),
booking.status, booking.paid, booking.user, booking.due, booking.date;
passenger.bid (booking reference); departure.pkg (package id), departure.slots.
Keeping these shapes means the frontend rewrite is mostly about swapping the
data source, not reshaping objects.
"""
from __future__ import annotations

from . import db


def package(p: dict) -> dict:
    return {
        "id": p["id"],
        "name": p["name"],
        "days": p["days"],
        "price": p["price"],
        "desc": p["description"],
        "img": p["image"],
        "stops": p["stops"],
        "active": bool(p["active"]),
    }


def departure(d: dict) -> dict:
    return {
        "id": d["id"],
        "pkg": d["package_id"],
        "date": d["date"],
        "slots": d["available_slots"],
        "active": bool(d["active"]),
    }


def booking(b: dict) -> dict:
    """Frontend expects these exact keys. `date` is the departure date."""
    return {
        "id": b["reference"],
        "user": b["user_email"],
        "user_id": b["user_id"],
        "pkg": b["package_id"],
        "dep": b["departure_id"],
        "date": b["departure_date"],
        "qty": b["quantity"],
        "price": b["unit_price"],
        "status": b["status"],
        "paid": b["payment_status"],
        "due": b["deadline"],
        "created_at": b["created_at"],
    }


def passenger(p: dict) -> dict:
    return {
        "id": p["id"],
        "bid": p["booking_reference"],
        "name": p["name"],
        "birth": p["birth_date"],
    }


def payment(p: dict) -> dict:
    return {
        "id": p["id"],
        "booking_id": p["booking_reference"],
        "reference": p["reference"],
        "amount": p["amount"],
        "method": p["method"],
        "result": p["result"],
        "created_at": p["created_at"],
    }


# --------------------------------------------------------------------------- #
# Joins used to flatten bookings for serialization.
# --------------------------------------------------------------------------- #
BOOKING_SELECT = """
    SELECT b.id, b.reference, b.user_id, u.email AS user_email,
           b.departure_id, d.package_id, d.date AS departure_date,
           b.quantity, b.unit_price, b.status, b.payment_status,
           b.deadline, b.created_at
    FROM bookings b
    JOIN users u ON u.id = b.user_id
    JOIN departures d ON d.id = b.departure_id
"""

PASSENGER_SELECT = """
    SELECT p.id, b.reference AS booking_reference, p.name, p.birth_date
    FROM passengers p
    JOIN bookings b ON b.id = p.booking_id
"""

PAYMENT_SELECT = """
    SELECT pay.id, b.reference AS booking_reference, pay.reference,
           pay.amount, pay.method, pay.result, pay.created_at
    FROM payments pay
    JOIN bookings b ON b.id = pay.booking_id
"""


def get_booking_by_ref(ref: str) -> dict | None:
    return db.q(BOOKING_SELECT + " WHERE b.reference = ?", (ref,), one=True)


def list_passengers_for_booking(ref: str) -> list[dict]:
    return db.q(PASSENGER_SELECT + " WHERE b.reference = ?", (ref,))
