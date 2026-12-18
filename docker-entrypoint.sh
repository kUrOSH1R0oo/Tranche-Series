#!/bin/sh
# Seven Winds container entrypoint.
# 1. Create the schema (idempotent -- CREATE TABLE IF NOT EXISTS).
# 2. Seed demo data (safe on an existing volume: inserts are skipped if present).
# 3. Create the director account from env vars when provided.
# 4. Hand over to gunicorn on 0.0.0.0:8080.
set -e
cd /app

export SW_DATABASE="${SW_DATABASE:-instance/sw_tours.db}"
# Leave at 0 while serving plain HTTP on :8080. Set SW_COOKIE_SECURE=1 once
# you put the container behind an HTTPS reverse proxy, or session cookies
# will not be sent by browsers and logins will break.
export SW_COOKIE_SECURE="${SW_COOKIE_SECURE:-0}"

python -m sw_tours.manage initdb
python -m sw_tours.manage seed

if [ -n "$SW_DIRECTOR_EMAIL" ] && [ -n "$SW_DIRECTOR_PASSWORD" ]; then
    python -m sw_tours.manage create-director \
        ${SW_DIRECTOR_NAME:+--name "$SW_DIRECTOR_NAME"} \
        --email "$SW_DIRECTOR_EMAIL" \
        ${SW_DIRECTOR_PHONE:+--phone "$SW_DIRECTOR_PHONE"} \
        >/dev/null
    echo "Director account ready: $SW_DIRECTOR_EMAIL"
fi

# WSGI server. 2 workers x 4 threads is a good SQLite-friendly default; tune
# with WEB_WORKERS/WEB_THREADS. Gunicorn binds 0.0.0.0:8080.
WEB_WORKERS="${WEB_WORKERS:-2}"
WEB_THREADS="${WEB_THREADS:-4}"
exec gunicorn --workers "$WEB_WORKERS" --threads "$WEB_THREADS" \
    --bind 0.0.0.0:8080 --access-logfile - --error-logfile - \
    --forwarded-allow-ips '*' \
    app:app
