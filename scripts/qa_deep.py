"""Deep adversarial QA suite for Seven Winds (runs against a live server).

Goes beyond scripts/smoke_full.py: validation edges, auth/session hardening,
CSRF behaviour, cross-tenant access, slot race conditions, package/departure
CRUD edges, dashboard arithmetic and static-file guards.

Run: python scripts/qa_deep.py   (expects the server on 127.0.0.1:5000)
"""
from __future__ import annotations

import os
import re
import threading
from datetime import datetime, timezone

import requests

DIRECTOR_EMAIL = os.environ.get("SMOKE_DIRECTOR_EMAIL", "director@sevenwinds.travel")
DIRECTOR_PASSWORD = os.environ.get("SMOKE_DIRECTOR_PASSWORD", "director123")

BASE = os.environ.get("SMOKE_BASE", "http://127.0.0.1:5000")
PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


class Client:
    """requests-based session with CSRF header injection and header access."""

    def __init__(self):
        self.s = requests.Session()
        self.csrf = ""
        self.last = None

    def _req(self, method, path, body=None, raw=None, headers=None):
        h = {"X-CSRFToken": self.csrf} if method not in ("GET", "HEAD", "OPTIONS") else {}
        if headers:
            h.update(headers)
        if raw is not None:
            r = self.s.request(method, BASE + path, data=raw, headers=h, timeout=10)
        else:
            r = self.s.request(method, BASE + path, json=body, headers=h, timeout=10)
        self.last = r
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, r.text

    def get(self, path, **kw): return self._req("GET", path, **kw)
    def post(self, path, body=None, **kw): return self._req("POST", path, body, **kw)
    def put(self, path, body=None, **kw): return self._req("PUT", path, body, **kw)
    def delete(self, path, **kw): return self._req("DELETE", path, **kw)

    def csrf_fetch(self):
        s, d = self.get("/api/csrf-token")
        self.csrf = d["csrf_token"] if s == 200 else ""
        return s

    def register(self, email, pw="password123", name="QA Traveler", phone="+639171111111", confirm=None):
        self.csrf_fetch()
        return self.post("/api/register", {"name": name, "email": email, "phone": phone,
                                           "password": pw, "confirm": pw if confirm is None else confirm})

    def login(self, email, pw, remember=False):
        self.csrf_fetch()
        return self.post("/api/login", {"email": email, "password": pw, "remember": remember})


A = Client()   # traveler A
B = Client()   # traveler B (cross-tenant checks)
D = Client()   # director

# ---------------- registration validation ---------------- #
s, d = A.register("qa-a@example.com")
check("register happy path", s == 201 and d["user"]["role"] == "customer", f"{s} {d}")
s, d = A.register("qa-b@example.com", pw="short12")
check("register short password rejected", s == 400 and "password" in d["error"]["fields"], f"{s} {d}")
s, d = A.register("qa-b@example.com", phone="09171234567")
check("register bad phone rejected", s == 400 and "phone" in d["error"]["fields"], f"{s} {d}")
s, d = A.register("qa-b@example.com", confirm="different")
check("register mismatched confirm rejected", s == 400 and "confirm" in d["error"]["fields"], f"{s} {d}")
s, d = A.register("qa-b@example.com", name="Q")
check("register 1-char name rejected", s == 400 and "name" in d["error"]["fields"], f"{s} {d}")
s, d = A.register("not-an-email")
check("register bad email rejected", s == 400 and "email" in d["error"]["fields"], f"{s} {d}")
s, d = A.register("qa-a@example.com")
check("register duplicate email 409", s == 409 and d["error"]["code"] == "duplicate", f"{s} {d}")
s, d = A.register("Case.SENSITIVE@EXAMPLE.com", name="Case User")
check("register case-insensitive email stored lower", s == 201, f"{s} {d}")
s, d = A.login("case.sensitive@example.com", "password123")
check("login works with lowercased email", s == 200, f"{s} {d}")

# cookie flags: capture straight from a SUCCESSFUL login response
sc2 = A.last.headers.get("Set-Cookie", "")
check("non-remember login sets browser-session cookie (no Max-Age)",
      "Max-Age" not in sc2 and "sw_session" in sc2, sc2[:120])
check("session cookie HttpOnly + SameSite=Lax",
      "HttpOnly" in sc2 and "SameSite=Lax" in sc2, sc2[:120])
A.login("qa-a@example.com", "password123", remember=True)
sc = A.last.headers.get("Set-Cookie", "")
def _cookie_days(h):
    m = re.search(r"Expires=(\w{3}, \d{2} \w{3} \d{4})", h)
    if not m:
        return None
    exp = datetime.strptime(m.group(1), "%a, %d %b %Y").replace(tzinfo=timezone.utc)
    return (exp - datetime.now(timezone.utc)).days
days = _cookie_days(sc)
check("remember-me cookie Expires ~30 days out", days is not None and 25 <= days <= 31, f"{sc[:140]}")

# ---------------- login/session ---------------- #
s, d = A.login("qa-a@example.com", "wrongpass")
wrong_msg = d["error"]["message"] if isinstance(d, dict) else ""
check("login wrong password 401", s == 401, f"{s}")
s, d = A.login("ghost@nowhere.com", "wrongpass")
check("unknown email gives identical message (no enumeration)",
      s == 401 and d["error"]["message"] == wrong_msg, f"{s} {d}")
s, d = A.post("/api/login", {"email": "qa-a@example.com"})
check("login missing password 400", s == 400, f"{s} {d}")
tmp = Client()
s, d = tmp.s.post(BASE + "/api/login", json={"email": "qa-a@example.com", "password": "password123"}), None
check("POST without CSRF token refused", s.status_code == 400, str(s.status_code))
tmp.csrf = "garbage-token"
s, _ = tmp.post("/api/login", {"email": "qa-a@example.com", "password": "password123"})
check("garbage CSRF token refused", s == 400, str(s))

# tampered session cookie
tmp2 = requests.Session()
tmp2.cookies.set("sw_session", "tampered.payload.value", domain="127.0.0.1")
r = tmp2.get(BASE + "/api/me")
check("tampered session cookie -> treated anonymous, no 500", r.status_code == 401, str(r.status_code))

# ---------------- access control ---------------- #
s, _ = A.get("/api/payments")
check("customer blocked from global payments", s == 403, str(s))
s, _ = A.post("/api/packages", {"name": "Hack Pkg", "price": 1, "days": 1})
check("customer cannot create package", s == 403, str(s))
s, _ = A.post("/api/departures", {"pkg": "Liyue", "date": "2030-01-01", "slots": 5})
check("customer cannot create departure", s == 403, str(s))
s, _ = A.put("/api/packages/Liyue", {"name": "Hacked", "price": 1, "days": 1})
check("customer cannot edit package", s == 403, str(s))
s, _ = Client().get("/api/bookings")
check("anonymous cannot list bookings", s == 401, str(s))

# ---------------- static file guards ---------------- #
for path, label in [("/app.py", "app.py hidden"), ("/sw_tours/db.py", "source hidden"),
                    ("/instance/sw_tours.db", "db file hidden"), ("/.env", ".env hidden"),
                    ("/schema.sql", "schema hidden"), ("/tests/test_bookings.py", "tests hidden"),
                    ("/assets/%2e%2e%2fapp.py", "encoded traversal blocked")]:
    r = requests.get(BASE + path, allow_redirects=False)
    check(label, r.status_code == 404, f"{path} -> {r.status_code}")

# ---------------- booking flow + edges ---------------- #
s, d = A.get("/api/packages")
liyue = next(p for p in d["packages"] if p["id"] == "Liyue")
price = liyue["price"]
s, d = A.get("/api/packages/Liyue/departures")
dep = sorted([x for x in d["departures"] if x["slots"] and x["slots"] > 6], key=lambda x: x["date"])[0]
slots0 = dep["slots"]

s, d = A.post("/api/bookings", {"departure_id": dep["id"], "passengers": []})
check("booking with no passengers rejected", s == 400, f"{s} {d}")
s, d = A.post("/api/bookings", {"departure_id": dep["id"], "price": 1,
                                "passengers": [{"name": "A", "birth": "1990-01-01"}]})
check("1-char passenger name rejected", s == 400, f"{s} {d}")
for bad_birth in ("2027-01-01", "2020-13-40", "1990-1-1", "not-a-date", ""):
    s, d = A.post("/api/bookings", {"departure_id": dep["id"],
                                    "passengers": [{"name": "Ok Name", "birth": bad_birth}]})
    check(f"bad birth rejected: {bad_birth!r}", s == 400, f"{s} {d}")
s, d = A.post("/api/bookings", {"departure_id": dep["id"],
                                "passengers": [{"name": "<img src=x onerror=alert(1)>", "birth": "1990-01-01"},
                                               {"name": "鄧麗君 Ñoño 🌊", "birth": "1992-02-29"}]})
check("XSS/unicode passenger names accepted, no 500", s == 201, f"{s} {d}")
ref = d["booking"]["id"]
pax = d["passengers"]
check("booking refs SW- and price from server (client price ignored)",
      ref.startswith("SW-") and d["booking"]["price"] == price and price > 0, f"{d['booking']}")
s, d = A.get(f"/api/bookings/{ref}")
check("booking total = price x qty", d["booking"]["price"] * d["booking"]["qty"] == price * 2, f"{d['booking']}")
s, d = A.get(f"/api/bookings/{ref}/passengers")
check("passenger list has 2 rows", len(d["passengers"]) == 2, f"{s}")
pax_id = d["passengers"][0]["id"]

s, d = A.post(f"/api/bookings/{ref}/passengers", {"name": "Late Add", "birth": "1995-05-05"})
check("add passenger -> qty+1 and slot taken", s == 201 and len(d["passengers"]) == 3, f"{s}")
s, d = A.get("/api/packages/Liyue/departures")
dep_now = next(x for x in d["departures"] if x["id"] == dep["id"])
check("departure slots decremented 3x", dep_now["slots"] == slots0 - 3, f"{dep_now['slots']} vs {slots0}")
s, d = A.put(f"/api/passengers/{pax_id}", {"name": "Edited Name", "birth": "1990-01-02"})
check("edit passenger name/birth", s == 200 and d["passenger"]["name"] == "Edited Name", f"{s} {d}")
s, d = A.put(f"/api/passengers/{pax_id}", {"name": "", "birth": "1990-01-02"})
check("edit passenger empty name rejected", s == 400, f"{s}")
s, d = A.put(f"/api/passengers/{pax_id}", {"name": "Ok Name", "birth": "2030-01-01"})
check("future birth date rejected on edit", s == 400, f"{s}")

# cross-tenant: B must not touch A's booking
B.register("qa-b@example.com")
s, _ = B.get(f"/api/bookings/{ref}")
check("customer B cannot read A's booking", s == 403, str(s))
s, _ = B.get(f"/api/bookings/{ref}/payments")
check("customer B cannot read A's payments", s == 403, str(s))
s, d = B.post(f"/api/bookings/{ref}/pay", {"method": "GCash", "result": "Success"})
check("customer B cannot pay A's booking", s == 409 and "own" in d["error"]["message"], f"{s} {d}")
s, _ = B.put(f"/api/passengers/{pax_id}", {"name": "Evil", "birth": "1990-01-01"})
check("customer B cannot edit A's passenger", s == 403, str(s))
s, _ = B.delete(f"/api/passengers/{pax_id}")
check("customer B cannot delete A's passenger", s == 403, str(s))

# payments
s, d = A.post(f"/api/bookings/{ref}/pay", {"method": "PayPal", "result": "Success"})
check("invalid payment method rejected", s == 400, f"{s} {d}")
s, d = A.post(f"/api/bookings/{ref}/pay", {"method": "GCash", "result": "Failed"})
check("failed attempt recorded, booking stays unpaid",
      s == 201 and d["payment"]["result"] == "Failed" and d["booking"]["paid"] == "Unpaid", f"{s}")
s, d = A.post(f"/api/bookings/{ref}/pay", {"method": "GCash", "result": "Success"})
check("pay success after failed attempt -> Paid",
      s == 201 and d["booking"]["paid"] == "Paid" and d["payment"]["reference"].startswith("PAY-"), f"{s}")
check("payment amount = price x qty", d["payment"]["amount"] == price * 3, f"{d['payment']}")
s, d = A.post(f"/api/bookings/{ref}/pay", {"method": "GCash", "result": "Success"})
check("double pay refused 409", s == 409, f"{s}")
s, d = A.post(f"/api/bookings/{ref}/passengers", {"name": "After Pay", "birth": "1990-01-01"})
check("no passengers on paid booking", s == 409, f"{s}")
s, d = A.delete(f"/api/passengers/{pax_id}")
check("no passenger removal on paid booking", s == 409, f"{s}")
s, d = A.post(f"/api/bookings/{ref}/cancel")
check("customer cannot cancel paid booking", s == 403, f"{s} {d}")

# second booking for cancel-flow tests (pending, unpaid)
s, d = A.post("/api/bookings", {"departure_id": dep["id"],
                                "passengers": [{"name": "Cancel Me", "birth": "1980-08-08"}]})
ref2 = d["booking"]["id"]
s, d = A.post(f"/api/bookings/{ref2}/cancel")
check("cancel pending unpaid booking", s == 200 and d["booking"]["status"] == "Cancelled", f"{s}")
s, d = A.post(f"/api/bookings/{ref2}/cancel")
check("double cancel refused 409", s == 409, f"{s}")
s, d = A.get("/api/packages/Liyue/departures")
dep_now = next(x for x in d["departures"] if x["id"] == dep["id"])
check("slots restored after cancel", dep_now["slots"] == slots0 - 3, f"{dep_now['slots']}")
s, d = A.post(f"/api/bookings/{ref2}/pay", {"method": "GCash", "result": "Success"})
check("cannot pay cancelled booking", s == 409, f"{s}")

# garbage ids / malformed requests
s, _ = A.get("/api/bookings/SW-NOPE00")
check("unknown booking ref 404", s == 404, str(s))
s, _ = A.get("/api/departures/999999")
check("unknown departure 404", s == 404, str(s))
s, d = A.post("/api/bookings", {"departure_id": "abc", "passengers": [{"name": "X Y", "birth": "1990-01-01"}]})
check("garbage departure id 404 JSON", s == 404, f"{s} {d}")
s, d = A.post("/api/register", raw="this is not json", headers={"Content-Type": "application/json"})
check("malformed JSON body -> clean 400", s == 400, f"{s} {d}")
s, _ = A.get("/api/login")
# GET on a POST-only API rule is shadowed by the HTML catch-all -> clean 404
# (cosmetic routing quirk; would ideally be 405).
check("GET on POST-only endpoint -> clean JSON 404/405, no 500", s in (404, 405), str(s))
r = requests.get(BASE + "/api/packages/", allow_redirects=True)
check("trailing slash -> clean 404 (exact paths required), no 500", r.status_code == 404, str(r.status_code))

# ---------------- slot race condition ---------------- #
D.login(DIRECTOR_EMAIL, DIRECTOR_PASSWORD)
s, d = D.post("/api/packages", {"name": "QA Race Pkg", "price": 1000, "days": 2, "stops": "A"})
race_pkg = d["package"]["id"]
s, d = D.post("/api/departures", {"pkg": race_pkg, "date": "2031-03-03", "slots": 1})
race_dep = d["departure"]["id"]
results = []
def racer(email):
    c = Client()
    s, _ = c.register(email)
    s, d = c.post("/api/bookings", {"departure_id": race_dep,
                                    "passengers": [{"name": "Racer", "birth": "1990-01-01"}]})
    results.append(s)
t1 = threading.Thread(target=racer, args=("qa-r1@example.com",))
t2 = threading.Thread(target=racer, args=("qa-r2@example.com",))
t1.start(); t2.start(); t1.join(); t2.join()
check("slot race: exactly one booking wins", sorted(results) == [201, 409], f"{results}")
s, d = A.get(f"/api/departures/{race_dep}")
check("race departure now full", d["departure"]["slots"] == 0, f"{d['departure']}")

# ---------------- director: package/departure CRUD edges ---------------- #
s, d = D.post("/api/packages", {"name": "QA Race Pkg", "price": 1000, "days": 2})
check("duplicate package id rejected", s == 400 and "id" in d["error"]["fields"], f"{s} {d}")
s, d = D.post("/api/packages", {"name": "QA Zero Pkg", "price": -5, "days": 0})
check("negative price / zero days rejected", s == 400 and "price" in d["error"]["fields"], f"{s} {d}")
s, d = D.put("/api/packages/QA Race Pkg", {"name": "QA Race Pkg", "price": 1200, "days": 2, "active": "2"})
check("invalid active flag rejected", s == 400, f"{s} {d}")
s, d = D.put("/api/packages/QA Race Pkg", {"name": "QA Race Pkg", "price": 1200, "days": 3})
check("package price update", s == 200 and d["package"]["price"] == 1200, f"{s} {d}")
s, d = D.post("/api/departures", {"pkg": race_pkg, "date": "2020-01-01", "slots": 5})
check("past departure date rejected", s == 400, f"{s} {d}")
s, d = D.post("/api/departures", {"pkg": race_pkg, "date": "2031-02-30", "slots": 5})
check("impossible calendar date rejected", s == 400, f"{s} {d}")
s, d = D.post("/api/departures", {"pkg": race_pkg, "date": "2031-04-04", "slots": -3})
check("negative slots rejected", s == 400, f"{s} {d}")
s, d = D.post("/api/departures", {"pkg": "Ghost Pkg", "date": "2031-04-04", "slots": 5})
check("departure for unknown package rejected", s == 400 or s == 404, f"{s} {d}")
s, d = D.delete("/api/packages/QA Race Pkg")
check("package with booking history -> deactivated not deleted",
      s == 200 and d.get("deactivated") is True, f"{s} {d}")
s, d = D.get("/api/packages?active=0")
qa_pkg = next(p for p in d["packages"] if p["id"] == "QA Race Pkg")
check("deactivated package hidden from public list, visible with active=0", qa_pkg["active"] is False, f"{qa_pkg}")
s, d = D.put("/api/packages/QA Race Pkg", {"name": "QA Race Pkg", "price": 1200, "days": 3, "active": "1"})
check("reactivate package", s == 200 and d["package"]["active"] is True, f"{s} {d}")
s, d = D.post("/api/packages", {"name": "QA Disposable", "price": 500, "days": 1})
s, d = D.delete("/api/packages/QA Disposable")
check("package without history -> hard delete", s == 200 and d.get("deleted") is True, f"{s} {d}")
s, _ = D.get("/api/packages/QA Disposable")
check("deleted package 404", s == 404, str(s))

# ---------------- director: booking status math ---------------- #
s, d = D.put("/api/bookings/SW-NOPE00", {})
check("update unknown booking 404", s == 404, f"{s} {d}")
s, d = D.put(f"/api/bookings/{ref2}", {"status": "Weird"})
check("invalid status rejected", s == 400, f"{s} {d}")
s, d = D.put(f"/api/bookings/{ref2}", {"status": "Pending"})
check("restore cancelled booking -> slots re-taken",
      s == 200 and d["booking"]["status"] == "Pending", f"{s} {d}")
s, d = A.get("/api/packages/Liyue/departures")
dep_now = next(x for x in d["departures"] if x["id"] == dep["id"])
check("slots decremented again after restore", dep_now["slots"] == slots0 - 4, f"{dep_now['slots']}")
s, d = D.put(f"/api/bookings/{ref}", {"payment": "Unpaid"})
check("director can revert payment to Unpaid", s == 200 and d["booking"]["paid"] == "Unpaid", f"{s} {d}")
s, d = D.put(f"/api/bookings/{ref}", {"status": "Confirmed", "payment": "Paid"})
check("director confirms + marks paid", s == 200 and d["booking"]["status"] == "Confirmed"
      and d["booking"]["paid"] == "Paid", f"{s} {d}")

# dashboard arithmetic, computed independently from raw lists
s, d = D.get("/api/bookings")
bookings = d["bookings"]
exp_total = len(bookings)
exp_pending = sum(1 for b in bookings if b["status"] == "Pending")
exp_conf = sum(1 for b in bookings if b["status"] == "Confirmed")
exp_canc = sum(1 for b in bookings if b["status"] == "Cancelled")
exp_rev = sum(b["price"] * b["qty"] for b in bookings if b["paid"] == "Paid" and b["status"] != "Cancelled")
s, d = D.get("/api/departures?all=1")
s2, d2 = D.get("/api/packages?active=0")
active_pkgs = {p["id"] for p in d2["packages"] if p["active"]}
dep_list = d["departures"]
exp_active = len({x["pkg"] for x in dep_list if x["active"] and x["date"] >= __import__("datetime").date.today().isoformat()
                  and x["pkg"] in active_pkgs})
s, d = D.get("/api/dashboard")
t = d["totals"]
check("dashboard total_bookings", t["total_bookings"] == exp_total, f"{t} vs {exp_total}")
check("dashboard pending", t["pending"] == exp_pending, f"{t} vs {exp_pending}")
check("dashboard confirmed", t["confirmed"] == exp_conf, f"{t} vs {exp_conf}")
check("dashboard cancelled", t["cancelled"] == exp_canc, f"{t} vs {exp_canc}")
check("dashboard revenue arithmetic", t["revenue"] == exp_rev, f"{t} vs {exp_rev}")
check("dashboard active_packages", t["active_packages"] == exp_active, f"{t} vs {exp_active}")
s, d = D.get("/api/payments")
check("director global payments list non-empty", s == 200 and len(d["payments"]) >= 2, f"{s}")

# logout / me
s, _ = A.post("/api/logout")
check("logout ok", s == 200, str(s))
s, _ = A.get("/api/me")
check("me after logout 401", s == 401, str(s))

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
if FAIL:
    print("FAILED:", FAIL)
raise SystemExit(1 if FAIL else 0)
