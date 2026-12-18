"""Seven Winds Travel & Tours -- Flask application factory."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, send_from_directory, abort
from flask.sessions import SecureCookieSessionInterface
from flask_wtf import CSRFProtect

from .config import Config
from . import db

csrf = CSRFProtect()

ROOT = Path(__file__).resolve().parent.parent  # the project root (site folder)


class SessionInterface(SecureCookieSessionInterface):
    """Cookie lifetime: "remember me" sessions use REMEMBER_LIFETIME (30 days);
    other permanent sessions use PERMANENT_SESSION_LIFETIME; non-permanent
    sessions get a browser-session cookie (no expiry attribute)."""

    def get_expiration_time(self, app, session):
        if not session.permanent:
            return None
        seconds = (app.config["REMEMBER_LIFETIME"] if session.get("_remember")
                   else app.permanent_session_lifetime.total_seconds())
        return datetime.now(timezone.utc) + timedelta(seconds=seconds)

# Directories served to the browser. Source files (.py, .env, schema.sql,
# tests, instance/) are deliberately NOT in this list.
SERVED_DIRS = ("css", "js", "assets", "nations")
SERVED_HTML = ("index.html", "customer.html", "director.html")


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.from_object(config_class)

    db.init_app(app)
    csrf.init_app(app)
    app.session_interface = SessionInterface()

    # Exempt the login/register endpoints only? No -- CSRF protects all state
    # changes. The fetch() layer sends X-CSRFToken on every mutation.

    from .routes.auth import bp as auth_bp
    from .routes.catalog import bp as catalog_bp
    from .routes.bookings import bp as bookings_bp
    from .routes.payments import bp as payments_bp
    from .routes.dashboard import bp as dashboard_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(dashboard_bp)

    # ----- Page routes: serve the existing HTML entry points only. -------- #
    @app.get("/")
    def index_page():
        return send_from_directory(ROOT, "index.html")

    @app.get("/<path:page>")
    def static_page(page):
        # Reject dot segments first: send_from_directory normalises "a/../b"
        # and would happily serve files back at the project root (e.g.
        # /assets/%2e%2e%2fapp.py leaking app.py source).
        clean = page.replace("\\", "/")
        if ".." in clean.split("/"):
            abort(404)
        # Allow exact HTML entry points and anything inside served dirs.
        if page in SERVED_HTML:
            return send_from_directory(ROOT, page)
        first = page.split("/", 1)[0]
        if first in SERVED_DIRS:
            return send_from_directory(ROOT, page)
        # Anything else (.py, .env, schema.sql, tests/, instance/, ...) -> 404.
        abort(404)

    @app.errorhandler(404)
    def _nf(_e):
        from .helpers import err
        return err("Not found.", status=404)

    @app.errorhandler(400)
    def _bad(_e):
        from .helpers import err
        # CSRF failures land here; return a clean JSON error.
        msg = str(getattr(_e, "description", _e)) or "Bad request."
        if "CSRF" in msg:
            return err("Your session expired. Reload and try again.", status=400,
                       code="csrf_failed")
        return err(msg, status=400, code="bad_request")

    @app.errorhandler(405)
    def _mna(_e):
        from .helpers import err
        return err("Method not allowed.", status=405, code="method_not_allowed")

    @app.errorhandler(500)
    def _ise(_e):  # noqa: ARG001
        from .helpers import err
        return err("Server error.", status=500, code="server_error")

    return app
