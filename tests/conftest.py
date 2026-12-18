"""Shared pytest fixtures.

Each test gets a fresh temp database and a Flask test client. CSRF is disabled
in testing so the tests can focus on business rules; CSRF is still exercised
manually in the smoke scripts.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Force a fixed secret and a temp DB before importing the app.
os.environ["SW_SECRET_KEY"] = "test-secret-fixed"

from sw_tours.app import create_app  # noqa: E402
from sw_tours import db as db_mod  # noqa: E402
from sw_tours import seed as seed_mod  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402


@pytest.fixture
def tmp_db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def app(tmp_db_path):
    # Point the app at a fresh temp database.
    db_mod.DEFAULT_DB = tmp_db_path
    db_mod.init_db(tmp_db_path)
    seed_mod.seed(reset=True)
    # Add a director account for tests.
    conn = db_mod.connect_direct(tmp_db_path)
    try:
        conn.execute(
            "INSERT INTO users (name, email, phone, password_hash, role) "
            "VALUES (?, ?, ?, ?, 'director')",
            ("Director", "director@test.com", "+639180000099",
             generate_password_hash("director123")),
        )
        conn.commit()
    finally:
        conn.close()

    app = create_app()
    # Point the running app at the same temp DB the fixture seeded.
    app.config["DATABASE"] = str(tmp_db_path)
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def customer(app):
    """Register + log in a fresh customer on its own client."""
    c = app.test_client()
    c.post("/api/register", json={
        "name": "Cust One", "email": "cust@test.com", "phone": "+639171112233",
        "password": "cust1234", "confirm": "cust1234",
    })
    return c


@pytest.fixture
def director(app):
    """Log in as the director on its own client (independent of `customer`)."""
    c = app.test_client()
    c.post("/api/login", json={"email": "director@test.com", "password": "director123"})
    return c


def login_as(client, email, password):
    client.post("/api/login", json={"email": email, "password": password})
