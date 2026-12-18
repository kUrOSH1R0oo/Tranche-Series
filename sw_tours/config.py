"""App configuration. The secret key and database path come from the
environment; sensible defaults are only used for local development.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    """Minimal .env loader (no third-party dependency): KEY=VALUE lines,
    blanks and # comments ignored, values may be quoted. Existing real
    environment variables always win; the file only fills the gaps."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


# .env is optional; Docker deployments pass real env vars via compose.
_load_env_file(ROOT / ".env")


class Config:
    # Secret key MUST come from the environment in production.
    SECRET_KEY = os.environ.get("SW_SECRET_KEY", "dev-only-insecure-secret-change-me")
    DATABASE = os.environ.get("SW_DATABASE", "instance/sw_tours.db")
    # Debug off by default. Set SW_DEBUG=1 to enable locally.
    DEBUG = os.environ.get("SW_DEBUG", "0") == "1"
    # Session cookies: HttpOnly, SameSite=Lax; Secure only when served over HTTPS.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SW_COOKIE_SECURE", "0") == "1"
    SESSION_COOKIE_NAME = "sw_session"
    # Default session lifetime; "remember me" extends it via PERMANENT_SESSION_LIFETIME.
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24  # 1 day without "remember me"
    REMEMBER_LIFETIME = 60 * 60 * 24 * 30     # 30 days with "remember me"
    # Flask-WTF: CSRF delivered via header for fetch() calls.
    WTF_CSRF_TIME_LIMIT = None
    WTF_CSRF_HEADERS = ["X-CSRFToken"]
