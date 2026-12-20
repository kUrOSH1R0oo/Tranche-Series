"""End-to-end smoke test against a live server with CSRF protection ENABLED.

Covers the full demo flow: register -> browse -> book -> pay -> passenger
add/edit/DELETE -> director login -> edit departure -> confirm booking ->
package delete-with-history -> access-control negatives -> expire-now sweep.
Run: python scripts/smoke_full.py  (expects the server on 127.0.0.1:5000)
"""
from __future__ import annotations

import os
import sqlite3
import sys

DIRECTOR_EMAIL = os.environ.get("SMOKE_DIRECTOR_EMAIL", "director@sevenwinds.travel")
DIRECTOR_PASSWORD = os.environ.get("SMOKE_DIRECTOR_PASSWORD", "director123")

BASE = os.environ.get("SMOKE_BASE", "http://127.0.0.1:5000")
DB = os.environ.get("SMOKE_DB", "instance/sw_tours.db")  # run from the project root

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


class Client:
    """requests-based session: cookie handling for bare IP hosts is reliable,
    unlike http.cookiejar's default policy."""

    def __init__(self):
        import requests
        self.s = requests.Session()
        self.csrf = ""

    def _req(self, method, path, body=None):
        headers = {}
        if method not in ("GET", "HEAD", "OPTIONS"):
            headers["X-CSRFToken"] = self.csrf
        r = self.s.request(method, BASE + path, json=body, headers=headers, timeout=10)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, r.text

    def get(self, path):
        return self._req("GET", path)

    def post(self, path, body=None):
        return self._req("POST", path, body)

    def put(self, path, body=None):
        return self._req("PUT", path, body)

    def delete(self, path):
        return self._req("DELETE", path)

    def fetch_csrf(self):
        s, d = self.get("/api/csrf-token")
        self.csrf = d["csrf_token"] if s == 200 else ""
        return s

    def post_no_csrf(self, path, body=None):
        """Mutation with the CSRF header deliberately omitted."""
        r = self.s.request("POST", BASE + path, json=body,
                           headers={"X-CSRFToken": ""}, timeout=10)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, r.text


def backdate(ref):
    conn = sqlite3.connect(DB)
    conn.execute("UPDATE bookings SET deadline = '2000-01-01 00:00:00' WHERE reference = ?", (ref,))
    conn.commit()
    conn.close()


def slots_of(dep_id):
    conn = sqlite3.connect(DB)
    v = conn.execute("SELECT available_slots FROM departures WHERE id = ?", (dep_id,)).fetchone()[0]
    conn.close()
    return v


def main():
    c = Client()
    check("csrf token fetch", c.fetch_csrf() == 200)

    # CSRF negative: mutation without the token must fail.
    s, d = c.post_no_csrf("/api/login", {"email": "x@x.com", "password": "wrong00"})
    check("mutation without CSRF token rejected", s == 400 and d.get("error", {}).get("code") == "csrf_failed", f"{s} {d}")
    c.fetch_csrf()

    # Register.
    s, d = c.post("/api/register", {"name": "Smoke Tester", "email": "smoke@test.com",
                                    "phone": "+639171239999", "password": "smoke123",
                                    "confirm": "smoke123"})
    check("register", s == 201 and d["user"]["role"] == "customer", f"{s} {d}")
    s, d = c.get("/api/me")
    check("me after register", s == 200 and d["user"]["email"] == "smoke@test.com")

    # Catalog.
    s, d = c.get("/api/packages")
    check("packages public read", s == 200 and len(d["packages"]) == 7)
    s, d = c.get("/api/packages/Liyue/departures")
    check("departures public read", s == 200 and d["departures"])
    dep = next(x for x in d["departures"] if x["slots"] >= 3)

    # Booking.
    s, d = c.post("/api/bookings", {"departure_id": dep["id"], "passengers": [
        {"name": "Smoke One", "birth": "1999-05-01"}, {"name": "Smoke Two", "birth": "2001-07-15"}]})
    check("create booking", s == 201, f"{s} {d}")
    ref = d["booking"]["id"]
    check("booking qty + price server-set", d["booking"]["qty"] == 2 and d["booking"]["price"] == 15000)
    before = slots_of(dep["id"])
    check("slots deducted", before == dep["slots"] - 2, f"{before} vs {dep['slots']}-2")

    # Passenger management (DELETE exercises the CSRF-header fix).
    s, d = c.post(f"/api/bookings/{ref}/passengers", {"name": "Smoke Three", "birth": "2002-03-03"})
    check("add passenger", s == 201 and len(d["passengers"]) == 3, f"{s} {d}")
    check("add passenger used a slot", slots_of(dep["id"]) == before - 1,
          f"{slots_of(dep['id'])} vs {before}-1")
    pax_id = d["passengers"][2]["id"]
    s, d = c.put(f"/api/passengers/{pax_id}", {"name": "Smoke Renamed", "birth": "2002-03-03"})
    check("edit passenger", s == 200 and d["passenger"]["name"] == "Smoke Renamed", f"{s} {d}")
    s, d = c.delete(f"/api/passengers/{pax_id}")
    check("delete passenger (CSRF on DELETE)", s == 200, f"{s} {d}")
    check("delete passenger returned slot", slots_of(dep["id"]) == before,
          f"{slots_of(dep['id'])} vs {before}")

    # Bad birth date rejected.
    s, d = c.post(f"/api/bookings/{ref}/passengers", {"name": "Bad Date", "birth": "31-02-2020"})
    check("invalid birth date rejected", s == 400, f"{s} {d}")

    # Pay.
    s, d = c.post(f"/api/bookings/{ref}/pay", {"method": "GCash", "result": "Success"})
    check("pay success", s == 201 and d["booking"]["paid"] == "Paid" and d["booking"]["status"] == "Pending", f"{s} {d}")
    s, d = c.post(f"/api/bookings/{ref}/pay", {"method": "GCash", "result": "Success"})
    check("double pay refused", s == 409, f"{s} {d}")
    s, d = c.get(f"/api/bookings/{ref}/payments")
    check("payment history", s == 200 and d["payments"][0]["reference"].startswith("PAY-"))

    # Access control negatives (customer session).
    s, d = c.get("/api/payments")
    check("customer blocked from global payments", s == 403)
    s, d = c.get("/api/dashboard")
    check("customer blocked from dashboard", s == 403)
    s, d = c.post("/api/packages", {"name": "Hack", "price": 1, "days": 1})
    check("customer blocked from package create", s == 403)
    c.post("/api/logout", {})

    # Director flow.
    d2 = Client()
    d2.fetch_csrf()
    s, d = d2.post("/api/login", {"email": DIRECTOR_EMAIL, "password": DIRECTOR_PASSWORD})
    check("director login", s == 200 and d["user"]["role"] == "director", f"{s} {d}")
    s, d = d2.get("/api/dashboard")
    check("dashboard totals", s == 200 and d["totals"]["revenue"] > 0, f"{s} {d}")
    s, d = d2.get("/api/bookings")
    check("director sees all bookings", s == 200 and any(b["id"] == ref for b in d["bookings"]))

    # Edit a departure (server-side PUT the frontend dedit now targets correctly).
    s, d = d2.put(f"/api/departures/{dep['id']}", {"pkg": dep["pkg"], "date": dep["date"], "slots": 99})
    check("director edits departure slots", s == 200 and d["departure"]["slots"] == 99, f"{s} {d}")
    # Past date on create rejected.
    s, d = d2.post("/api/departures", {"pkg": "Liyue", "date": "2020-01-01", "slots": 5})
    check("past departure date rejected", s == 400 and "past" in d["error"]["fields"]["date"], f"{s} {d}")
    # Garbage date rejected.
    s, d = d2.post("/api/departures", {"pkg": "Liyue", "date": "soon", "slots": 5})
    check("garbage departure date rejected", s == 400, f"{s} {d}")

    # Confirm the booking, then cancel paths.
    s, d = d2.put(f"/api/bookings/{ref}", {"status": "Confirmed"})
    check("director confirms booking", s == 200 and d["booking"]["status"] == "Confirmed", f"{s} {d}")
    s, d = d2.put(f"/api/bookings/{ref}", {"status": "Cancelled"})
    check("director cancels paid booking", s == 200 and d["booking"]["status"] == "Cancelled", f"{s} {d}")
    s, d = d2.put(f"/api/bookings/{ref}", {"status": "Confirmed"})
    check("restore booking", s == 200 and d["booking"]["status"] == "Confirmed", f"{s} {d}")

    # Package delete with booking history -> deactivate, not delete.
    s, d = d2.delete("/api/packages/Liyue")
    check("package with history deactivated", s == 200 and d.get("deactivated") is True, f"{s} {d}")
    s, d = d2.put("/api/packages/Liyue", {"name": "Liyue Journey", "desc": "cultural & scenic exploration",
                                          "price": 15000, "days": 4, "img": "assets/img/nations/liyue-hero.jpg",
                                          "stops": "Liyue Harbor, Mount Aocang, Wangshu Inn", "active": 1})
    check("reactivate package", s == 200 and d["package"]["active"] is True, f"{s} {d}")

    d2.post("/api/logout", {})

    # Expiry sweep: fresh booking, backdate, expire-now CLI effect visible via API.
    c2 = Client()
    c2.fetch_csrf()
    c2.post("/api/register", {"name": "Expiry User", "email": "expiry@test.com",
                              "phone": "+639171238888", "password": "expiry123", "confirm": "expiry123"})
    s, d = c2.get("/api/packages/Liyue/departures")
    dep2 = next(x for x in d["departures"] if x["slots"] >= 1)
    s, d = c2.post("/api/bookings", {"departure_id": dep2["id"], "passengers": [{"name": "Exp One", "birth": "1990-01-01"}]})
    ref2 = d["booking"]["id"]
    slots_before = slots_of(dep2["id"])
    backdate(ref2)
    s, d = c2.get(f"/api/bookings/{ref2}")
    check("sweep cancels expired booking on request", s == 200 and d["booking"]["status"] == "Cancelled", f"{s} {d}")
    check("slots returned by sweep", slots_of(dep2["id"]) == slots_before + 1, f"{slots_of(dep2['id'])} vs {slots_before}+1")
    s, d = c2.post(f"/api/bookings/{ref2}/pay", {"method": "Card", "result": "Success"})
    check("expired booking cannot be paid", s == 409, f"{s} {d}")
    c2.post("/api/logout", {})

    # Static serving + source-file blocking.
    s, d = c.get("/index.html")
    check("index.html served", s == 200)
    s, d = c.get("/js/portal/core.js")
    check("portal js served", s == 200)
    s, d = c.get("/app.py")
    check("source files blocked", s == 404)
    s, d = c.get("/sw_tours/schema.sql")
    check("schema blocked", s == 404)
    s, d = c.get("/no-such-page")
    check("unknown page 404 JSON", s == 404 and isinstance(d, dict), f"{s} {d}")

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
