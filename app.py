"""Convenience entrypoint: `python app.py` runs the dev server.

The real app factory lives in sw_tours/app.py; this file just imports it so
the existing project layout (root run) keeps working.
"""
from __future__ import annotations

from sw_tours.app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"])
