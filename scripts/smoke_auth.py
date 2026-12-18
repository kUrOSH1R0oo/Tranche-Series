"""Quick smoke test for auth endpoints (run with python, not pytest)."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # project root

from sw_tours.app import create_app

app = create_app()
app.config.update(TESTING=True)
c = app.test_client()

def show(label, r):
    print(f"--- {label}: {r.status_code} ---")
    print(r.get_data(as_text=True)[:400])

# CSRF token first.
r = c.get("/api/csrf-token")
show("csrf", r)
token = r.get_json()["csrf_token"]

# Register a new customer.
r = c.post("/api/register", json={
    "name": "Test User", "email": "test@x.com", "phone": "+639171112233",
    "password": "secret123", "confirm": "secret123",
}, headers={"X-CSRFToken": token})
show("register", r)

# me while logged in.
r = c.get("/api/me")
show("me", r)

# logout.
r = c.post("/api/logout", headers={"X-CSRFToken": token})
show("logout", r)

# login with wrong password.
r = c.post("/api/login", json={"email": "test@x.com", "password": "nope"}, headers={"X-CSRFToken": token})
show("login-wrong", r)

# login with correct password.
r = c.post("/api/login", json={"email": "test@x.com", "password": "secret123"}, headers={"X-CSRFToken": token})
show("login-ok", r)

# login as director.
r = c.post("/api/login", json={"email": "director@sevenwinds.test", "password": "director123"}, headers={"X-CSRFToken": token})
show("login-director", r)
