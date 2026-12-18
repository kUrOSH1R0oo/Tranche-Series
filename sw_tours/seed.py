"""Seed the database with the demo data from the original mock layer.

Package ids are the nation names (e.g. 'Mondstadt') so the existing frontend
artwork lookups -- ART[id], crest(id), pkg(id) -- keep working unchanged.
"""
from __future__ import annotations

import secrets
from datetime import timedelta

from werkzeug.security import generate_password_hash

from . import db

# Mirrors js/data.js PACKAGE_DATA.
PACKAGE_DATA = [
    {"nation": "Mondstadt", "days": 3, "nights": 2, "price": 12500, "focus": "nature & cultural sightseeing"},
    {"nation": "Liyue", "days": 4, "nights": 3, "price": 15000, "focus": "cultural & scenic exploration"},
    {"nation": "Inazuma", "days": 6, "nights": 5, "price": 18000, "focus": "cultural heritage & island discovery"},
    {"nation": "Sumeru", "days": 3, "nights": 2, "price": 14000, "focus": "nature & cultural exploration"},
    {"nation": "Fontaine", "days": 5, "nights": 4, "price": 20000, "focus": "culture, architecture & art"},
    {"nation": "Natlan", "days": 4, "nights": 3, "price": 16500, "focus": "adventure & cultural exploration"},
    {"nation": "Snezhnaya", "days": 5, "nights": 4, "price": 22000, "focus": "winter & scenic exploration"},
]

# Mirrors the seed() artwork table in js/portal/core.js.
ART = {
    "Mondstadt": ["nations/mondstadt-hero.jpg", "Cider Lake, Windrise, Grand Cathedral"],
    "Liyue": ["nations/liyue-hero.jpg", "Liyue Harbor, Mount Aocang, Wangshu Inn"],
    "Inazuma": ["inazuma/hero.jpg", "Ritou, Grand Narukami Shrine, Inazuma City"],
    "Sumeru": ["nations/sumeru-hero.jpg", "Sumeru City, Gandharva Ville, Caravan Ribat"],
    "Fontaine": ["fontaine/hero.jpg", "Court of Fontaine, Opera Epiclese, Lucine Fountain"],
    "Natlan": ["natlan/hero.webp", "Tepeacac, Echoes Canyon, Springs Basin"],
    "Snezhnaya": ["snezhnaya/hero.webp", "Zapolyarny Palace, Frost-bound Valleys, Glacial Outposts"],
}


def _later(days: int, base=None) -> str:
    """Return a date `days` from `base` (UTC today by default) as YYYY-MM-DD."""
    from datetime import datetime, timezone
    base = base or datetime.now(timezone.utc)
    return (base + timedelta(days=days)).strftime("%Y-%m-%d")


def _ref(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3).upper()}"


def seed(reset: bool = False) -> None:
    """Create schema (if missing) and insert demo packages, departures, a demo
    customer and two bookings with passengers. `reset=True` drops all rows
    first so seeding is idempotent during development.
    """
    db.init_db()
    conn = db.connect_direct()
    try:
        if reset:
            for t in ("payments", "passengers", "bookings", "departures", "packages", "users"):
                conn.execute(f"DELETE FROM {t}")
            # Reset sqlite_sequence so ids start clean.
            conn.execute("DELETE FROM sqlite_sequence")

        # Demo customer (no password -- they must register or you must set one
        # via the create-director flow). We create a known demo login so the
        # seeded bookings are viewable; the password is shown by the CLI.
        demo_email = "traveler@example.com"
        demo_pw = "traveler123"  # shown by the CLI; not a "real" secret
        row = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO users (name, email, phone, password_hash, role) "
                "VALUES (?, ?, ?, ?, 'customer')",
                ("Ana Reyes", demo_email, "+639170000001",
                 generate_password_hash(demo_pw)),
            )
        demo_user_id = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()[0]

        # Packages + two departures each (matches original seed: offsets 21+i and 49+i).
        today = db.today()
        for i, p in enumerate(PACKAGE_DATA):
            art = ART[p["nation"]]
            conn.execute(
                "INSERT INTO packages (id, name, days, price, description, image, stops, active) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 1) "
                "ON CONFLICT(id) DO UPDATE SET name=excluded.name, days=excluded.days, "
                "price=excluded.price, description=excluded.description, "
                "image=excluded.image, stops=excluded.stops",
                (
                    p["nation"],
                    f"{p['nation']} Journey",
                    p["days"],
                    p["price"],
                    f"{p['days']} days and {p['nights']} nights of {p['focus']}.",
                    f"assets/img/{art[0]}",
                    art[1],
                ),
            )
            for j, off in enumerate((21 + i, 49 + i)):
                date = _later(off)
                # Avoid duplicate (package_id, date) rows on re-seed.
                exists = conn.execute(
                    "SELECT 1 FROM departures WHERE package_id = ? AND date = ?",
                    (p["nation"], date),
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO departures (package_id, date, available_slots, active) "
                        "VALUES (?, ?, ?, 1)",
                        (p["nation"], date, 8 if j == 0 else 12),
                    )

        # Two demo bookings on the customer, mirroring the original seed.
        def _booking(ref, nation, qty, status, payment, dep_offset):
            """Insert a demo booking. Returns True only when a row was created,
            so re-seeding an existing database is safe (UNIQUE reference)."""
            if conn.execute("SELECT 1 FROM bookings WHERE reference = ?", (ref,)).fetchone():
                return False
            dep = conn.execute(
                "SELECT id, date, available_slots FROM departures "
                "WHERE package_id = ? ORDER BY date LIMIT 1 OFFSET ?",
                (nation, dep_offset),
            ).fetchone()
            if not dep:
                return False
            price = conn.execute("SELECT price FROM packages WHERE id = ?", (nation,)).fetchone()[0]
            deadline = db.add_days_dt(db.utcnow(), 3)
            conn.execute(
                "INSERT INTO bookings (reference, user_id, departure_id, quantity, "
                "unit_price, status, payment_status, deadline) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (ref, demo_user_id, dep["id"], qty, price, status, payment, deadline),
            )
            # Keep slots consistent with the seeded bookings.
            if status != "Cancelled":
                new_slots = max(0, dep["available_slots"] - qty)
                conn.execute("UPDATE departures SET available_slots = ? WHERE id = ?",
                             (new_slots, dep["id"]))
            return True

        b1 = _booking("SW-1001", "Liyue", 2, "Confirmed", "Paid", 0)
        b2 = _booking("SW-1002", "Fontaine", 1, "Pending", "Unpaid", 0)
        # Demo payment for the paid booking (only for a freshly created booking;
        # a pre-existing SW-1001 already has its payment from the first seed).
        if b1:
            bid = conn.execute("SELECT id FROM bookings WHERE reference = 'SW-1001'").fetchone()[0]
            amount = conn.execute("SELECT unit_price * quantity AS amt FROM bookings "
                                  "WHERE reference = 'SW-1001'").fetchone()["amt"]
            conn.execute(
                "INSERT INTO payments (booking_id, reference, amount, method, result) "
                "VALUES (?, ?, ?, 'GCash', 'Success')",
                (bid, _ref("PAY"), amount),
            )

        # Passengers for the demo bookings (skipped when already present).
        pax_rows = [
            ("SW-1001", "Ana Reyes", "1998-04-12"),
            ("SW-1001", "Marco Reyes", "1996-09-30"),
            ("SW-1002", "Ana Reyes", "1998-04-12"),
        ]
        for ref, name, birth in pax_rows:
            bid = conn.execute("SELECT id FROM bookings WHERE reference = ?", (ref,)).fetchone()
            if not bid or conn.execute(
                "SELECT 1 FROM passengers WHERE booking_id = ? AND name = ? AND birth_date = ?",
                (bid[0], name, birth),
            ).fetchone():
                continue
            conn.execute(
                "INSERT INTO passengers (booking_id, name, birth_date) VALUES (?, ?, ?)",
                (bid[0], name, birth),
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # Surface the demo password via the CLI caller (printed by manage.py).
    return demo_pw
