"""Price-calculation tests: server computes totals, ignores browser-supplied
prices, freezes unit_price at booking time."""
import pytest

from sw_tours import db


def _departure(app):
    with app.app_context():
        conn = db.connect_direct()
        row = conn.execute(
            "SELECT d.id, p.price FROM departures d JOIN packages p ON p.id = d.package_id "
            "WHERE d.active = 1 ORDER BY d.id LIMIT 1"
        ).fetchone()
        conn.close()
        return row["id"], row["price"]


def test_server_sets_unit_price_from_package(customer, app):
    dep_id, price = _departure(app)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"},
                       {"name": "B B", "birth": "2000-01-02"}],
        # Browser tries to send a fake price; server must ignore it.
        "price": 1, "unit_price": 1, "amount": 1,
    })
    assert r.status_code == 201
    b = r.get_json()["booking"]
    assert b["price"] == price  # from the package, not the browser
    # Total = price * qty
    assert b["qty"] * b["price"] == price * 2


def test_payment_amount_from_booking_not_browser(customer, app):
    dep_id, price = _departure(app)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"},
                       {"name": "B B", "birth": "2000-01-02"}],
    })
    ref = r.get_json()["booking"]["id"]
    # Browser sends a fake amount; server must ignore it.
    r = customer.post(f"/api/bookings/{ref}/pay",
                      json={"method": "GCash", "result": "Success", "amount": 1})
    assert r.status_code == 201
    pay = r.get_json()["payment"]
    assert pay["amount"] == price * 2  # server-computed


def test_revenue_counts_paid_non_cancelled(director, app):
    r = director.get("/api/dashboard")
    totals = r.get_json()["totals"]
    # Seeded: SW-1001 is Paid & Confirmed (15000 * 2 = 30000).
    assert totals["revenue"] == 30000


def test_unit_price_frozen_after_booking(customer, app):
    """Even if the package price changes later, the booking's unit_price stays."""
    dep_id, price = _departure(app)
    r = customer.post("/api/bookings", json={
        "departure_id": dep_id,
        "passengers": [{"name": "A A", "birth": "2000-01-01"}],
    })
    ref = r.get_json()["booking"]["id"]
    assert r.get_json()["booking"]["price"] == price
    # Director changes the package price.
    with app.app_context():
        conn = db.connect_direct()
        pkg_id = conn.execute("SELECT package_id FROM departures WHERE id = ?", (dep_id,)).fetchone()[0]
        conn.execute("UPDATE packages SET price = price + 9999 WHERE id = ?", (pkg_id,))
        conn.commit()
        conn.close()
    b = customer.get(f"/api/bookings/{ref}").get_json()["booking"]
    assert b["price"] == price  # frozen
