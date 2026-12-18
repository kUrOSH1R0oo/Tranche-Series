"""Slot-handling tests: atomic booking+deduction, slot race, cancel returns
slots, restore needs enough slots, passenger add/remove adjusts slots."""
import pytest

from sw_tours import db


def _departure_slots(app, dep_id):
    with app.app_context():
        conn = db.connect_direct()
        s = conn.execute("SELECT available_slots FROM departures WHERE id = ?", (dep_id,)).fetchone()[0]
        conn.close()
        return s


def _find_departure(app):
    with app.app_context():
        conn = db.connect_direct()
        row = conn.execute(
            "SELECT id FROM departures WHERE active = 1 AND available_slots >= 2 ORDER BY id LIMIT 1"
        ).fetchone()
        conn.close()
        return row[0]


def test_booking_deducts_slots(customer, app):
    dep_id = _find_departure(app)
    before = _departure_slots(app, dep_id)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"},
                       {"name": "B B", "birth": "2000-01-02"}],
    })
    assert r.status_code == 201
    assert _departure_slots(app, dep_id) == before - 2


def test_slot_race_second_booking_refused(app, client):
    """Two customers cannot take the last slots."""
    # Create a departure with exactly 1 slot.
    with app.app_context():
        conn = db.connect_direct()
        conn.execute("INSERT INTO departures (package_id, date, available_slots, active) "
                     "VALUES ('Mondstadt', '2030-01-01', 1, 1)")
        conn.commit()
        dep_id = conn.execute("SELECT id FROM departures WHERE date='2030-01-01'").fetchone()[0]
        conn.close()

    # Register two customers (distinct phones).
    for i, email in enumerate(("a@t.com", "b@t.com")):
        client.post("/api/register", json={
            "name": f"Racer{i}", "email": email, "phone": f"+6391700000{i:02d}",
            "password": "pass1234", "confirm": "pass1234",
        })
        client.post("/api/logout")

    # First takes the slot.
    client.post("/api/login", json={"email": "a@t.com", "password": "pass1234"})
    r1 = client.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    assert r1.status_code == 201
    client.post("/api/logout")

    # Second is refused.
    client.post("/api/login", json={"email": "b@t.com", "password": "pass1234"})
    r2 = client.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "B B", "birth": "2000-01-02"}],
    })
    assert r2.status_code == 409
    assert r2.get_json()["error"]["code"] == "no_slots"


def test_cancel_returns_slots(customer, app):
    dep_id = _find_departure(app)
    before = _departure_slots(app, dep_id)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"},
                       {"name": "B B", "birth": "2000-01-02"}],
    })
    ref = r.get_json()["booking"]["id"]
    assert _departure_slots(app, dep_id) == before - 2
    r = customer.post(f"/api/bookings/{ref}/cancel")
    assert r.status_code == 200
    assert _departure_slots(app, dep_id) == before  # returned once


def test_cancel_twice_does_not_double_return_slots(customer, app):
    dep_id = _find_departure(app)
    before = _departure_slots(app, dep_id)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    customer.post(f"/api/bookings/{ref}/cancel")
    after_first = _departure_slots(app, dep_id)
    # Second cancel refused.
    r2 = customer.post(f"/api/bookings/{ref}/cancel")
    assert r2.status_code == 409
    assert _departure_slots(app, dep_id) == after_first  # no extra return


def test_restore_cancelled_needs_slots(director, app):
    # Mark SW-1002 as already Cancelled and force its departure to 0 slots,
    # so restoring (qty 1) is impossible. We set the state directly to avoid
    # the cancel step itself returning a slot.
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute(
            "SELECT departure_id FROM bookings WHERE reference = 'SW-1002'"
        ).fetchone()[0]
        conn.execute("UPDATE bookings SET status = 'Cancelled' WHERE reference = 'SW-1002'")
        conn.execute("UPDATE departures SET available_slots = 0 WHERE id = ?", (dep_id,))
        conn.commit()
        conn.close()
    # Restore -> should be refused (0 slots available, qty 1).
    r = director.put("/api/bookings/SW-1002", json={"status": "Pending"})
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "no_slots"


def test_add_passenger_reduces_slot(customer, app):
    dep_id = _find_departure(app)
    before = _departure_slots(app, dep_id)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    assert _departure_slots(app, dep_id) == before - 1
    r = customer.post(f"/api/bookings/{ref}/passengers",
                      json={"name": "B B", "birth": "2000-01-02"})
    assert r.status_code == 201
    assert _departure_slots(app, dep_id) == before - 2
    # quantity now 2
    b = customer.get(f"/api/bookings/{ref}").get_json()["booking"]
    assert b["qty"] == 2


def test_remove_passenger_returns_slot(customer, app):
    dep_id = _find_departure(app)
    before = _departure_slots(app, dep_id)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"},
                       {"name": "B B", "birth": "2000-01-02"}],
    })
    ref = r.get_json()["booking"]["id"]
    pax = customer.get(f"/api/bookings/{ref}").get_json()["passengers"]
    r = customer.delete(f"/api/passengers/{pax[0]['id']}")
    assert r.status_code == 200
    assert _departure_slots(app, dep_id) == before - 1  # back to 1 used


def test_cannot_remove_last_passenger(customer, app):
    dep_id = _find_departure(app)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    pax = customer.get(f"/api/bookings/{ref}").get_json()["passengers"]
    r = customer.delete(f"/api/passengers/{pax[0]['id']}")
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "min_pax"


def test_cannot_exceed_20_travelers(customer, app):
    dep_id = _find_departure(app)
    # Make sure the departure has plenty of slots.
    with app.app_context():
        conn = db.connect_direct()
        conn.execute("UPDATE departures SET available_slots = 50 WHERE id = ?", (dep_id,))
        conn.commit()
        conn.close()
    pax = [{"name": f"P{i}", "birth": "2000-01-01"} for i in range(21)]
    r = customer.post("/api/bookings", json={"departure_id": dep_id, "passengers": pax})
    assert r.status_code == 400
