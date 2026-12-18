"""Command-line management tool.

Usage:
    python -m sw_tours.manage initdb        # create tables only
    python -m sw_tours.manage seed          # create tables + insert demo data
    python -m sw_tours.manage seed --reset  # wipe rows first, then seed
    python -m sw_tours.manage expire-now    # run the expiry sweep immediately
    python -m sw_tours.manage create-director --name "Director" --email d@x.com
        (prompts for a password; no password is hardcoded anywhere. Non-interactive
        mode: set SW_DIRECTOR_NAME, SW_DIRECTOR_EMAIL, SW_DIRECTOR_PHONE and
        SW_DIRECTOR_PASSWORD in the environment)
"""
from __future__ import annotations

import argparse
import getpass
import sys

from werkzeug.security import generate_password_hash

from . import db


def cmd_initdb(_args) -> int:
    db.init_db()
    print("Database initialised at", db.DEFAULT_DB)
    return 0


def cmd_seed(args) -> int:
    from . import seed as seed_mod
    pw = seed_mod.seed(reset=bool(args.reset))
    print("Database seeded.")
    print("Demo customer login: traveler@example.com /", pw)
    print("Director account: create it with `python -m sw_tours.manage create-director`.")
    return 0


def cmd_create_director(args) -> int:
    import os
    db.init_db()
    # Env vars make this non-interactive (used by the Docker entrypoint);
    # without them it prompts as before.
    name = args.name or os.environ.get("SW_DIRECTOR_NAME") or input("Director full name: ").strip()
    email = (args.email or os.environ.get("SW_DIRECTOR_EMAIL")
             or input("Director email: ")).strip().lower()
    if not name or not email:
        print("Name and email are required.", file=sys.stderr)
        return 2
    phone = args.phone or os.environ.get("SW_DIRECTOR_PHONE") \
        or input("Director phone (+639XXXXXXXXX): ").strip()
    if not phone.startswith("+639") or len(phone) != 13 or not phone[4:].isdigit():
        print("Phone must match +639XXXXXXXXX.", file=sys.stderr)
        return 2
    pw = os.environ.get("SW_DIRECTOR_PASSWORD") or getpass.getpass("Password (>= 8 chars): ")
    if len(pw) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        return 2
    pw2 = os.environ.get("SW_DIRECTOR_PASSWORD") or getpass.getpass("Confirm password: ")
    if pw != pw2:
        print("Passwords did not match.", file=sys.stderr)
        return 2
    conn = db.connect_direct()
    try:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            # Promote / update an existing director's password.
            conn.execute(
                "UPDATE users SET name = ?, phone = ?, password_hash = ?, role = 'director' "
                "WHERE id = ?",
                (name, phone, generate_password_hash(pw), existing["id"]),
            )
            print(f"Updated existing director account {email}.")
        else:
            conn.execute(
                "INSERT INTO users (name, email, phone, password_hash, role) "
                "VALUES (?, ?, ?, ?, 'director')",
                (name, email, phone, generate_password_hash(pw)),
            )
            print(f"Created director account {email}.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return 0


def cmd_expire_now(_args) -> int:
    """Force-run the expiry sweep: cancel every Pending/Unpaid booking whose
    deadline has passed and return its slots. Handy for demos — no need to
    wait three days for the automatic sweep."""
    from .app import create_app
    from .helpers import sweep_expired
    app = create_app()
    with app.app_context():
        n = sweep_expired()
    print(f"Expiry sweep complete: {n} booking(s) cancelled and slots returned.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sw_tours.manage", description="Seven Winds backend CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("initdb", help="create the database schema").set_defaults(func=cmd_initdb)

    s = sub.add_parser("seed", help="create schema + insert demo data")
    s.add_argument("--reset", action="store_true", help="wipe all rows before seeding")
    s.set_defaults(func=cmd_seed)

    x = sub.add_parser("expire-now", help="cancel expired unpaid bookings now (demo)")
    x.set_defaults(func=cmd_expire_now)

    d = sub.add_parser("create-director", help="create or update the Director account")
    d.add_argument("--name", help="Director full name")
    d.add_argument("--email", help="Director email (unique)")
    d.add_argument("--phone", help="Director phone (+639XXXXXXXXX)")
    d.set_defaults(func=cmd_create_director)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
