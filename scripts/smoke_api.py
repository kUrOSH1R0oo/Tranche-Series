"""Smoke test for catalog, bookings, passengers, payments, dashboard."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # project root

import os
DIRECTOR_EMAIL = os.environ.get("SMOKE_DIRECTOR_EMAIL", "director@sevenwinds.travel")
DIRECTOR_PASSWORD = os.environ.get("SMOKE_DIRECTOR_PASSWORD", "director123")

import json
from sw_tours.app import create_app
from sw_tours import db

app = create_app()
app.config.update(TESTING=True)


def login(client, email, pw, token, remember=False):
    return client.post("/api/login", json={"email": email, "password": pw, "remember": remember},
                       headers={"X-CSRFToken": token})


def tok(client):
    return client.get("/api/csrf-token").get_json()["csrf_token"]


with app.test_client() as c:
    t = tok(c)
    # Anonymous can read packages.
    r = c.get("/api/packages")
    print("anon packages:", r.status_code, len(r.get_json()["packages"]))
    r = c.get("/api/packages/Mondstadt/departures")
    print("anon departures:", r.status_code, len(r.get_json()["departures"]))
    # Anonymous cannot create a booking.
    r = c.post("/api/bookings", json={"departure_id": 1, "passengers": [{"name": "X", "birth": "2000-01-01"}]},
               headers={"X-CSRFToken": t})
    print("anon create booking:", r.status_code, r.get_json())

    # Customer login.
    print("login traveler:", login(c, "traveler@example.com", "traveler123", t).status_code)
    # List own bookings.
    r = c.get("/api/bookings")
    print("customer bookings:", r.status_code, [b["id"] for b in r.get_json()["bookings"]])
    # Create a booking on a Liyue departure.
    deps = c.get("/api/packages/Liyue/departures").get_json()["departures"]
    dep = deps[0]
    before_slots = dep["slots"]
    r = c.post("/api/bookings", json={
        "departure_id": dep["id"],
        "passengers": [{"name": "Paimon", "birth": "2010-05-05"},
                       {"name": "Amber", "birth": "2001-08-10"}],
    }, headers={"X-CSRFToken": t})
    print("create booking:", r.status_code, r.get_json().get("booking", {}).get("id"),
          "qty", r.get_json().get("booking", {}).get("qty"),
          "price", r.get_json().get("booking", {}).get("price"))
    new_ref = r.get_json()["booking"]["id"]
    # Slots reduced by 2.
    after = c.get(f"/api/packages/Liyue/departures").get_json()["departures"][0]
    print("slots before/after:", before_slots, after["slots"])
    # Add a passenger -> qty 3, slots -1.
    r = c.post(f"/api/bookings/{new_ref}/passengers", json={"name": "Lisa", "birth": "1995-09-09"},
               headers={"X-CSRFToken": t})
    print("add pax:", r.status_code, "count", len(r.get_json()["passengers"]))
    # Remove a passenger -> qty 2.
    pax = r.get_json()["passengers"][-1]
    r = c.delete(f"/api/passengers/{pax['id']}", headers={"X-CSRFToken": t})
    print("remove pax:", r.status_code)
    # Try to pay with bad method.
    r = c.post(f"/api/bookings/{new_ref}/pay", json={"method": "Cash", "result": "Success"},
               headers={"X-CSRFToken": t})
    print("bad pay method:", r.status_code)
    # Pay successfully.
    r = c.post(f"/api/bookings/{new_ref}/pay", json={"method": "GCash", "result": "Success"},
               headers={"X-CSRFToken": t})
    print("pay:", r.status_code, "amount", r.get_json().get("payment", {}).get("amount"),
          "booking paid", r.get_json().get("booking", {}).get("paid"),
          "status", r.get_json().get("booking", {}).get("status"))
    # Pay again -> refused.
    r = c.post(f"/api/bookings/{new_ref}/pay", json={"method": "GCash", "result": "Success"},
               headers={"X-CSRFToken": t})
    print("double pay:", r.status_code, r.get_json().get("error", {}).get("code"))
    # Customer cannot cancel a paid booking.
    r = c.post(f"/api/bookings/{new_ref}/cancel", headers={"X-CSRFToken": t})
    print("customer cancel paid:", r.status_code, r.get_json().get("error", {}).get("code"))
    # Try adding pax to paid booking -> refused.
    r = c.post(f"/api/bookings/{new_ref}/passengers", json={"name": "Kaeya", "birth": "1996-11-30"},
               headers={"X-CSRFToken": t})
    print("add pax to paid:", r.status_code, r.get_json().get("error", {}).get("code"))

    # Logout, login as director.
    c.post("/api/logout", headers={"X-CSRFToken": t})
    print("login director:", login(c, DIRECTOR_EMAIL, DIRECTOR_PASSWORD, t).status_code)
    # Dashboard.
    r = c.get("/api/dashboard")
    print("dashboard:", r.status_code, r.get_json()["totals"])
    # Director cancels the paid booking -> allowed, slots returned.
    r = c.post(f"/api/bookings/{new_ref}/cancel", headers={"X-CSRFToken": t})
    print("director cancel paid:", r.status_code, r.get_json().get("booking", {}).get("status"))
    # Director lists all payments.
    r = c.get("/api/payments")
    print("director payments:", r.status_code, len(r.get_json()["payments"]))
    # Director updates a booking status.
    r = c.put("/api/bookings/SW-1001", json={"status": "Confirmed"}, headers={"X-CSRFToken": t})
    print("director update SW-1001:", r.status_code, r.get_json().get("booking", {}).get("status"))
    # Customer cannot hit dashboard.
    c.post("/api/logout", headers={"X-CSRFToken": t})
    login(c, "traveler@example.com", "traveler123", t)
    r = c.get("/api/dashboard")
    print("customer dashboard:", r.status_code, r.get_json().get("error", {}).get("code"))
