"""Access-control tests: login, role, and record ownership on every
protected endpoint."""
import pytest


def get_json(r):
    return r.get_json()


def test_anon_cannot_list_bookings(client):
    r = client.get("/api/bookings")
    assert r.status_code == 401


def test_anon_cannot_create_booking(client):
    r = client.post("/api/bookings", json={"departure_id": 1, "passengers": []})
    assert r.status_code == 401


def test_anon_cannot_pay(client):
    r = client.post("/api/bookings/SW-1001/pay", json={"method": "GCash", "result": "Success"})
    assert r.status_code == 401


def test_anon_can_read_packages(client):
    assert client.get("/api/packages").status_code == 200
    assert client.get("/api/packages/Liyue/departures").status_code == 200


def test_customer_cannot_hit_dashboard(customer):
    r = customer.get("/api/dashboard")
    assert r.status_code == 403


def test_customer_cannot_create_package(customer):
    r = customer.post("/api/packages", json={"name": "X", "price": 100, "days": 1})
    assert r.status_code == 403


def test_customer_cannot_update_booking_status(customer):
    r = customer.put("/api/bookings/SW-1001", json={"status": "Confirmed"})
    assert r.status_code == 403


def test_customer_cannot_see_other_customer_booking(customer, client):
    # SW-1001 belongs to traveler@example.com (the seeded demo customer), not
    # cust@test.com.
    r = customer.get("/api/bookings/SW-1001")
    assert r.status_code == 403


def test_customer_cannot_pay_others_booking(customer):
    r = customer.post("/api/bookings/SW-1001/pay", json={"method": "GCash", "result": "Success"})
    assert r.status_code == 409  # forbidden-by-business-rule message


def test_director_can_see_all_bookings(director):
    r = director.get("/api/bookings")
    assert r.status_code == 200
    assert len(r.get_json()["bookings"]) >= 2


def test_director_can_hit_dashboard(director):
    r = director.get("/api/dashboard")
    assert r.status_code == 200
    assert "totals" in r.get_json()


def test_director_can_update_booking(director):
    r = director.put("/api/bookings/SW-1002", json={"status": "Confirmed"})
    assert r.status_code == 200
    assert r.get_json()["booking"]["status"] == "Confirmed"


def test_director_payments_global(director):
    r = director.get("/api/payments")
    assert r.status_code == 200


def test_customer_cannot_list_all_payments(customer):
    r = customer.get("/api/payments")
    assert r.status_code == 403
