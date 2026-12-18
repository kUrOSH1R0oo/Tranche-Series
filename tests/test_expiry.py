"""Expiry tests: expired unpaid Pending bookings are cancelled and their slots
returned on each relevant request."""
import pytest

from sw_tours import db


def _backdate(app, ref):
    with app.app_context():
        conn = db.connect_direct()
        conn.execute("UPDATE bookings SET deadline = '2000-01-01 00:00:00' WHERE reference = ?", (ref,))
        conn.commit()
        conn.close()


def _slots(app, dep_id):
    with app.app_context():
        conn = db.connect_direct()
        s = conn.execute("SELECT available_slots FROM departures WHERE id = ?", (dep_id,)).fetchone()[0]
        conn.close()
        return s


def test_expired_pending_cancelled_on_next_request(customer, app):
    # Book, then backdate the deadline.
    with app.app_context():
        conn = db.connect_direct()
        row = conn.execute(
            "SELECT d.id, d.available_slots FROM departures d WHERE d.active=1 ORDER BY d.id LIMIT 1"
        ).fetchone()
        dep_id = row["id"]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"},
                       {"name": "B B", "birth": "2000-01-02"}],
    })
    ref = r.get_json()["booking"]["id"]
    used = 2
    slots_after_book = _slots(app, dep_id)
    _backdate(app, ref)
    # Any authenticated request triggers the sweep via current_user().
    customer.get("/api/bookings")
    b = [x for x in customer.get("/api/bookings").get_json()["bookings"] if x["id"] == ref][0]
    assert b["status"] == "Cancelled"
    assert _slots(app, dep_id) == slots_after_book + used  # returned


def test_paid_booking_not_cancelled_by_expiry(customer, app):
    with app.app_context():
        conn = db.connect_direct()
        row = conn.execute(
            "SELECT d.id FROM departures d WHERE d.active=1 ORDER BY d.id LIMIT 1"
        ).fetchone()
        dep_id = row["id"]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    customer.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    _backdate(app, ref)
    customer.get("/api/bookings")
    b = [x for x in customer.get("/api/bookings").get_json()["bookings"] if x["id"] == ref][0]
    assert b["status"] != "Cancelled"
    assert b["paid"] == "Paid"


def test_expired_booking_cannot_be_paid(customer, app):
    with app.app_context():
        conn = db.connect_direct()
        row = conn.execute(
            "SELECT d.id FROM departures d WHERE d.active=1 ORDER BY d.id LIMIT 1"
        ).fetchone()
        dep_id = row["id"]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    _backdate(app, ref)
    # Pay triggers sweep_expired() first, so the booking is already cancelled.
    r = customer.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    assert r.status_code == 409
