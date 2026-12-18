"""Payment tests: owner-only, idempotent (no double pay), success marks Paid
but status stays Pending, failed leaves Unpaid, director sees history."""
import pytest

from sw_tours import db


def test_success_marks_paid_status_pending(customer, app):
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute("SELECT id FROM departures WHERE active=1 ORDER BY id LIMIT 1").fetchone()[0]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    r = customer.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    assert r.status_code == 201
    b = r.get_json()["booking"]
    assert b["paid"] == "Paid"
    assert b["status"] == "Pending"  # stays pending until director confirms


def test_failed_leaves_unpaid(customer, app):
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute("SELECT id FROM departures WHERE active=1 ORDER BY id LIMIT 1").fetchone()[0]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    r = customer.post(f"/api/bookings/{ref}/pay", json={"method": "Card", "result": "Failed"})
    assert r.status_code == 201
    assert r.get_json()["booking"]["paid"] == "Unpaid"


def test_double_pay_refused(customer, app):
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute("SELECT id FROM departures WHERE active=1 ORDER BY id LIMIT 1").fetchone()[0]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    customer.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    r = customer.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    assert r.status_code == 409


def test_owner_only_can_pay(customer, client, app):
    # cust@test.com owns a booking; register a second customer and try to pay.
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute("SELECT id FROM departures WHERE active=1 ORDER BY id LIMIT 1").fetchone()[0]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    client.post("/api/logout")
    client.post("/api/register", json={
        "name": "Other", "email": "other@test.com", "phone": "+639170000088",
        "password": "other123", "confirm": "other123",
    })
    r = client.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    assert r.status_code == 409  # cannot_pay (not owner)


def test_invalid_method_rejected(customer, app):
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute("SELECT id FROM departures WHERE active=1 ORDER BY id LIMIT 1").fetchone()[0]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    r = customer.post(f"/api/bookings/{ref}/pay", json={"method": "Cash", "result": "Success"})
    assert r.status_code == 400


def test_director_sees_payment_history(director, app):
    # SW-1001 has a seeded successful payment.
    r = director.get("/api/bookings/SW-1001/payments")
    assert r.status_code == 200
    pays = r.get_json()["payments"]
    assert len(pays) >= 1
    assert pays[0]["result"] == "Success"


def test_payment_reference_and_date_present(director, app):
    r = director.get("/api/payments")
    pays = r.get_json()["payments"]
    assert pays
    for p in pays:
        assert p["reference"].startswith("PAY-")
        assert p["created_at"]  # non-empty


def test_cancel_paid_director_only(customer, director, app):
    with app.app_context():
        conn = db.connect_direct()
        dep_id = conn.execute("SELECT id FROM departures WHERE active=1 ORDER BY id LIMIT 1").fetchone()[0]
        conn.close()
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    customer.post(f"/api/bookings/{ref}/pay", json={"method": "GCash", "result": "Success"})
    # Customer cannot cancel paid.
    r = customer.post(f"/api/bookings/{ref}/cancel")
    assert r.status_code == 403
    # Director can.
    r = director.post(f"/api/bookings/{ref}/cancel")
    assert r.status_code == 200
    assert r.get_json()["booking"]["status"] == "Cancelled"
