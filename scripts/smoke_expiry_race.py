"""Test expiry sweep and slot-race (two bookings taking the last slot)."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # project root

from sw_tours.app import create_app
from sw_tours import db

app = create_app()
app.config.update(TESTING=True)


def tok(c):
    return c.get("/api/csrf-token").get_json()["csrf_token"]


def login(c, email, pw, t):
    c.post("/api/login", json={"email": email, "password": pw}, headers={"X-CSRFToken": t})


# --- Expiry sweep: create a booking with a 3-day deadline, then backdate it. ---
with app.app_context():
    conn = db.connect_direct()
    # Make a fresh departure with exactly 2 slots.
    conn.execute("INSERT INTO departures (package_id, date, available_slots, active) "
                 "VALUES ('Mondstadt', '2030-01-01', 2, 1)")
    conn.commit()
    dep_id = conn.execute("SELECT id FROM departures WHERE date='2030-01-01'").fetchone()[0]
    conn.close()

with app.test_client() as c:
    t = tok(c)
    # Register two customers.
    for email in ("race1@x.com", "race2@x.com"):
        c.post("/api/register", json={
            "name": "Racer", "email": email, "phone": "+639170000099",
            "password": "racer123", "confirm": "racer123",
        }, headers={"X-CSRFToken": t})
        c.post("/api/logout", headers={"X-CSRFToken": t})

    # Race1 takes both remaining slots.
    login(c, "race1@x.com", "racer123", t)
    r = c.post("/api/bookings", json={
        "departure_id": dep_id, "passengers": [
            {"name": "A A", "birth": "2000-01-01"},
            {"name": "B B", "birth": "2000-01-02"},
        ],
    }, headers={"X-CSRFToken": t})
    print("race1 booking:", r.status_code, r.get_json().get("booking", {}).get("id"))
    c.post("/api/logout", headers={"X-CSRFToken": t})

    # Race2 tries to book 1 -> should be refused (no slots).
    login(c, "race2@x.com", "racer123", t)
    r = c.post("/api/bookings", json={
        "departure_id": dep_id, "passengers": [{"name": "C C", "birth": "2000-01-03"}],
    }, headers={"X-CSRFToken": t})
    print("race2 booking (should fail):", r.status_code,
          r.get_json().get("error", {}).get("code"),
          r.get_json().get("error", {}).get("message"))

# --- Expiry: backdate a booking's deadline and verify sweep cancels it. ---
with app.app_context():
    conn = db.connect_direct()
    # Take race1's booking and backdate its deadline to the past.
    conn.execute("UPDATE bookings SET deadline = '2000-01-01 00:00:00' "
                 "WHERE reference = (SELECT reference FROM bookings WHERE user_id = "
                 "(SELECT id FROM users WHERE email='race1@x.com') LIMIT 1)")
    conn.commit()
    # Capture slots before sweep.
    before = conn.execute("SELECT available_slots FROM departures WHERE id = ?", (dep_id,)).fetchone()[0]
    conn.close()

with app.test_client() as c:
    t = tok(c)
    login(c, "race1@x.com", "racer123", t)
    # Any authenticated GET that calls current_user() triggers sweep_expired().
    r = c.get("/api/bookings")
    bookings = {b["id"]: b for b in r.get_json()["bookings"]}
    expired = [b for b in bookings.values() if b["status"] == "Cancelled"]
    print("expired booking now cancelled:", len(expired) == 1, [b["id"] for b in expired])

with app.app_context():
    conn = db.connect_direct()
    after = conn.execute("SELECT available_slots FROM departures WHERE id = ?", (dep_id,)).fetchone()[0]
    conn.close()
    print("slots before/after sweep:", before, after, "(should be before+2)")
