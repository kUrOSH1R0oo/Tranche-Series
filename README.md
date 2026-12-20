# Seven Winds Travel & Tours

A tour-booking site for the seven nations of Teyvat. The public pages
(`index.html`, `nations/*.html`) are static HTML/CSS/vanilla JS. The customer
and director portals (`customer.html`, `director.html`) are hash-routed
single-page apps backed by a **Flask + SQLite** backend. Sign-in, registration
and the account pages use the public site's design system (Playfair Display +
Plus Jakarta Sans, navy and gold, pill buttons).

## Stack

- Python 3.10+, Flask, built-in `sqlite3` (parameterized queries, foreign keys on).
- Werkzeug password hashing, Flask sessions, Flask-WTF for CSRF protection.
- Vanilla JavaScript with `fetch()`. No frontend framework, no build step.
- The existing static pages (home, nations) keep using `js/data.js` for their
  package price estimates; the portals use the live API.

## Project layout

```
app.py                      Convenience entrypoint (imports sw_tours.app)
sw_tours/                   Backend package
  app.py                    Flask app factory + page/static serving
  config.py                 Config (secret key, cookies, DB path from env)
  db.py                     Connection helpers, query/run/txn, time utils
  helpers.py                JSON envelopes, login/role decorators, expiry sweep
  serializers.py            API object shapes the frontend consumes
  seed.py                   Demo data (packages, departures, bookings, payments)
  manage.py                 CLI: initdb / seed / expire-now / create-director
  schema.sql                Tables with CHECK constraints and foreign keys
  routes/
    auth.py                 register, login, logout, me, csrf-token
    catalog.py              packages + departures (public read, director CRUD)
    bookings.py             bookings + passengers (customer + director)
    payments.py             demo payments (owner pays, director sees history)
    dashboard.py            director totals
tests/                      pytest: access control, slots, pricing, expiry, payments
scripts/                    live-server smoke suites (smoke_full, qa_deep) + in-process smokes
css/ js/ assets/ nations/   Static frontend (portal.css = portal design system)
index.html customer.html director.html   Page entry points
requirements.txt .env.example .gitignore
Dockerfile docker-compose.yml docker-entrypoint.sh .dockerignore
```

## First-time setup

### macOS / Linux

```bash
# 1. Create a virtual environment and install dependencies.
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Create your .env from the example and set a real secret key.
cp .env.example .env
# Edit .env and set SW_SECRET_KEY to a long random string, e.g.:
#   python3 -c "import secrets; print(secrets.token_hex(32))"

# 3. Create the database schema and seed it with demo data.
python -m sw_tours.manage seed --reset
#    -> prints the demo customer login (traveler@example.com / traveler123)

# 4. Create the Director account (prompts for a password; nothing is hardcoded).
python -m sw_tours.manage create-director --name "Your Name" --email you@sevenwinds.test --phone +639180000001
```

### Windows (PowerShell)

```powershell
# 1. Create a virtual environment and install dependencies.
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Create your .env from the example and set a real secret key.
Copy-Item .env.example .env
# Edit .env and set SW_SECRET_KEY, e.g.:
#   py -c "import secrets; print(secrets.token_hex(32))"

# 3. Create the database schema and seed it with demo data.
py -m sw_tours.manage seed --reset

# 4. Create the Director account (prompts for a password).
py -m sw_tours.manage create-director --name "Your Name" --email you@sevenwinds.test --phone +639180000001
```

## Running the app

The Flask app serves the existing pages and the API from one origin, so the
portals can call `/api/*` with cookies and CSRF headers.

### macOS / Linux

```bash
source .venv/bin/activate
python app.py
#   -> serves on http://127.0.0.1:5000
```

Or with the Flask CLI:

```bash
flask --app sw_tours.app run --port 5000
```

### Windows (PowerShell)

```powershell
.venv\Scripts\Activate.ps1
py app.py
```

Then open:
- `http://127.0.0.1:5000/` — public site
- `http://127.0.0.1:5000/customer.html` — customer portal (sign in / register)
- `http://127.0.0.1:5000/director.html` — director portal (director login only)

For production, use the Docker setup below (gunicorn, port 8000, persistent
database volume); if you run bare-metal instead, put gunicorn
`sw_tours.app:create_app()` behind HTTPS and set `SW_COOKIE_SECURE=1` and
`SW_DEBUG=0` in `.env`.

## Testing locally before deploying

Two ways to run it on your own computer first:

### Option A — plain Python (quick look, development server)

The fastest way to click through the site. It uses Flask's development server
on `http://127.0.0.1:5000`, so it is *not* the exact production setup. Do the
"First-time setup" above (venv, `.env`, seed, create-director), then:

```bash
python app.py        # macOS/Linux        (py app.py on Windows)
```

Open `http://127.0.0.1:5000/`, `/customer.html` and `/director.html`.
`SW_DEBUG=1` in `.env` enables auto-reload and error pages while testing.

### Option B — Docker locally (recommended: identical to the VPS deployment)

Requires Docker Desktop (Windows/macOS) or Docker Engine with the compose
plugin (Linux). This runs the very same image, entrypoint and port you will
use on the VPS.

1. In the project folder (next to `docker-compose.yml`), create a `.env` file.
   Compose reads it automatically and fills in the container's variables — no
   `export` needed, and it works the same on Windows/macOS/Linux:

   ```
   SW_SECRET_KEY=paste-64-hex-chars-here
   SW_DIRECTOR_NAME=Local Director
   SW_DIRECTOR_EMAIL=director@sevenwinds.local
   SW_DIRECTOR_PHONE=+639180000001
   SW_DIRECTOR_PASSWORD=local-test-password
   ```

   Generate the secret key and paste its output over the placeholder:
   `python -c "import secrets; print(secrets.token_hex(32))"`

2. Build and start:

   ```bash
   docker compose up -d --build
   docker compose logs -f web        # wait for: Listening at: http://0.0.0.0:8000
   ```

3. Open in a browser:

   - `http://localhost:8000/` — public site
   - `http://localhost:8000/customer.html` — customer portal
     (demo customer: `traveler@example.com` / `traveler123`)
   - `http://localhost:8000/director.html` — director portal
     (sign in with the `SW_DIRECTOR_EMAIL` / `SW_DIRECTOR_PASSWORD` from the `.env`)

4. Useful commands while testing:

   ```bash
   docker compose logs -f web        # follow logs (Ctrl+C to stop following)
   docker compose restart web        # restart after changing code (rebuild needed)
   docker compose down               # stop and remove the container
   docker compose down -v            # stop AND wipe the database volume (full reset)
   docker compose up -d --build      # start again after edits
   ```

The SQLite database lives in the `sw_tours_data` volume, so registrations and
bookings survive restarts; only `docker compose down -v` deletes them.

Note: the `.env` file for Compose only feeds the container the variables the
compose file references (secret key, director bootstrap). Development settings
like `SW_DEBUG` do not apply inside the container.

## Hosting on a VPS with Docker (port 8000)

The repo ships a `Dockerfile`, a `docker-compose.yml` and a `docker-entrypoint.sh`.
On first start the container creates the schema, seeds the demo data (safe on an
existing volume — rows already present are skipped), creates the Director account
from environment variables, and serves with gunicorn on `0.0.0.0:8000`.

```bash
# 1. Copy the project folder to your VPS and cd into it.

# 2. Pick a real secret key and director password (both are required for a
#    serious deployment; the compose file substitutes them into the container).
export SW_SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
export SW_DIRECTOR_PASSWORD='choose-a-strong-password'
# Optionally rename the director account:
# export SW_DIRECTOR_NAME='Your Name'
# export SW_DIRECTOR_EMAIL='you@yourdomain.com'
# export SW_DIRECTOR_PHONE='+639180000001'

# 3. Build and run (detached). The site is now on http://YOUR-VPS-IP:8000
docker compose up -d --build

# 4. Watch it come up (healthcheck hits /api/packages every 30 s).
docker compose logs -f web

# Later: stop / rebuild / wipe the database volume
docker compose down
docker compose up -d --build
docker compose down -v        # WARNING: deletes the SQLite database volume
```

Notes:

- **Port**: host port 8000 → container port 8000. Change the left side in
  `docker-compose.yml` (`"80:8000"`) to serve on port 80.
- **Database**: SQLite lives in the `sw_tours_data` volume at `/app/instance`,
  so bookings survive restarts and rebuilds.
- **Secret key**: sessions are invalidated if `SW_SECRET_KEY` changes, so set
  it once (e.g. in a `.env` file next to `docker-compose.yml`) and keep it.
- **HTTPS**: the container serves plain HTTP on 8000. Put nginx/Caddy (or a
  cloud load balancer) in front for TLS, then set `SW_COOKIE_SECURE: "1"` in
  the compose environment so session cookies are only sent over HTTPS.
- **Tuning**: `WEB_WORKERS` (default 2) and `WEB_THREADS` (default 4) control
  gunicorn; 2 workers is a sensible ceiling for one SQLite file.
- **Demo data**: to start with an empty catalog instead of the demo packages,
  remove the `python -m sw_tours.manage seed` line from `docker-entrypoint.sh`.

## QA guide — how to set up and what to test

Three layers of QA ship with the project; run them in this order after any
change. Everything below assumes you finished "First-time setup" (venv,
`.env`, seed, director account) or "Option B — Docker locally".

### Layer 1 — automated unit tests (no server)

```bash
# macOS / Linux
source .venv/bin/activate
SW_SECRET_KEY=test-secret python -m pytest tests/ -v

# Windows
.venv\Scripts\Activate.ps1
$env:SW_SECRET_KEY="test-secret"; py -m pytest tests/ -v
```

Expected: **38 passed**. The suite covers access control (login, role,
ownership), slot handling (atomic booking, slot race, cancel returns slots,
restore needs slots, passenger add/remove adjusts slots, 1–20 travelers),
price calculation (server sets totals, ignores browser prices, freezes unit
price, revenue counts paid non-cancelled), expiry (sweep cancels overdue
unpaid Pending bookings and returns slots), and payments (owner-only,
idempotent, success marks Paid but status stays Pending, director history).

### Layer 2 — automated end-to-end suites (server running)

Start the app (`python app.py`) with a seeded database and the demo director
account (see "Demo accounts" below), then from the project root:

```bash
python scripts/smoke_full.py     # 40 checks — full demo flow with CSRF enabled
python scripts/qa_deep.py        # 99 checks — adversarial/edge cases (run after smoke_full)
```

Expected: `40 passed, 0 failed` and `99 passed, 0 failed`. Both suites use the
demo director login by default (`director@sevenwinds.travel` / `director123`);
if your director account differs, export `SMOKE_DIRECTOR_EMAIL` and
`SMOKE_DIRECTOR_PASSWORD` first. `smoke_full.py` reads the SQLite file
directly (to backdate deadlines and read slot counts), so on a non-default
database path also export `SMOKE_DB=path/to/sw_tours.db`. `qa_deep.py` leaves
a test package behind that changes the public package count, so run it after
`smoke_full.py` (or reset first with `python -m sw_tours.manage seed --reset`).
The other three scripts (`smoke_api.py`, `smoke_auth.py`,
`smoke_expiry_race.py`) are older in-process smokes that run against the
default database without a server.

Both suites also pass against the Docker deployment itself: point them at the
container (`SMOKE_BASE=http://127.0.0.1:8000`) — but note `smoke_full.py`'s
direct DB reads then need the file from the volume (see "QA against the
running container" below).

#### QA against the running container

To verify the actual deployment rather than the dev server:

```bash
# From the VPS, while the stack is up (host port 8000):
SMOKE_BASE=http://127.0.0.1:8000 \
SMOKE_DIRECTOR_EMAIL=director@sevenwinds.local \
SMOKE_DIRECTOR_PASSWORD=the-password-from-your-.env \
python scripts/qa_deep.py        # 99 checks, HTTP only — no DB file access
```

`qa_deep.py` needs only HTTP, so it runs against the container as-is. For
`smoke_full.py`, copy the database out of the volume first so its two direct
SQLite reads work (`docker compose cp` also works if your Docker version has
it):

```bash
docker run --rm -v sw_tours_data:/db -v $PWD:/out alpine \
    cp /db/sw_tours.db /out/container-db-copy.db
SMOKE_BASE=http://127.0.0.1:8000 \
SMOKE_DB=container-db-copy.db \
SMOKE_DIRECTOR_EMAIL=director@sevenwinds.local \
SMOKE_DIRECTOR_PASSWORD=the-password-from-your-.env \
python scripts/smoke_full.py
```

The suite's direct DB reads and its one deadline backdate all hit the
**copy**, never the live database file, so the running stack is unaffected.
For a fully isolated container test, run a second throwaway stack on another
port with its own volume: `docker compose -p qa up -d --build` after editing
the port mapping, test it, then `docker compose -p qa down -v`.

### Layer 3 — manual test-by-hand checklists

Use two browser windows: a normal window for the traveler and a private/
incognito window for the director — both portals share one session cookie per
browser, so one window is one logged-in user. Sign in as
`traveler@example.com` / `traveler123` in the first and as your director
account in the second. Port: `http://127.0.0.1:5000` (plain Python) or
`http://localhost:8000` (Docker).

### Traveler checklist — `customer.html`

1. **Register** ("Create an account"): name, email, phone `+639XXXXXXXXX`,
   password ≥ 8 chars + confirm. Wrong inputs show inline errors; success
   lands on an empty dashboard.
2. **Browse packages**: 7 demo journeys; the search box and the length /
   budget filters narrow the cards as you change them.
3. **Open a package** (e.g. Liyue Journey): itinerary, price per person, and
   a Departures table with future dates and slots left (full ones say Full).
4. **Book**: Book on a departure with slots → set travelers to 2 → fill both
   name + birth date rows → the total updates (2 × ₱15,000 = ₱30,000) →
   **Review booking** → confirm → you land on the invoice.
5. **Invoice**: reference `SW-…`, **Pending / Unpaid** badges, "time to pay"
   counting down from 3 days, and the "Demo payment. No real charge." notice.
6. **Passengers**: Edit and Remove work while unpaid; adding a passenger
   raises the total and takes one slot.
7. **Pay**: **Pay now** → GCash + Success → reference `PAY-…`, badges flip to
   **Paid**, the Pay button disappears, and passenger edit/remove is refused.
8. **My bookings**: search, status filter and column sorting work. The demo
   account's Pending/Unpaid booking has a **Cancel** button — cancel it and
   see the slots return on the package page (the paid one has no button).
9. **Log out**, then open a deep link such as `#invoice/SW-…` → you are asked
   to sign in first.

### Director checklist — `director.html`

1. **Log in** with the director account (a customer email is rejected with a
   notice). The dashboard totals and revenue reflect the bookings just made;
   the traveler's new booking sits in the queue as Pending.
2. **Booking queue → Update**: set the booking to **Confirmed** (Payment
   already reads Paid from the traveler's GCash payment). Reload the
   traveler's window: their invoice shows **Confirmed / Paid**.
3. **Departures → New departure**: package + future date + slots (e.g. 9) →
   it appears on the traveler's package page immediately. Edit slots to 0 →
   the row shows **Full** and the traveler's Book button disappears. Deleting
   a departure with bookings deactivates it instead of removing it.
4. **Packages → New package**: create one, edit its price, delete it — no
   booking history means a hard delete; with history it is deactivated and
   can be reactivated. All changes are instantly visible to the traveler.
5. **Passengers**: every passenger record across all bookings is listed.
6. **Payments**: the global history shows each attempt (Success and Failed)
   with references and amounts; each invoice shows its own history.
7. **Edge**: cancelling the traveler's **Paid** booking from the queue
   returns its slots (refunds are out of scope — no real money moves).

## Publishing to GitHub (new branch)

The tree is upload-ready: `.gitignore` already excludes `.env`, `instance/`
(the SQLite database), `__pycache__/` and `.pytest_cache/`, so no secrets and
no local data get committed. From the project folder:

```bash
git init                                  # only if it is not a repo yet
git checkout -b booking-app               # your new branch name
git add .
git status                                # sanity check: no .env, no instance/
git commit -m "Seven Winds: booking portals on Flask + SQLite (API, auth, slots, payments)"
git remote add origin git@github.com:<you>/<repo>.git
git push -u origin booking-app
```

If the GitHub repo already exists with a `main` branch, branch off it and
push, then open a pull request from `booking-app` into `main` on GitHub.
Keep the real `SW_SECRET_KEY` and `SW_DIRECTOR_PASSWORD` out of the repo —
set them in the VPS `.env` or as deploy secrets instead.

## Management commands

```bash
python -m sw_tours.manage initdb              # create tables only
python -m sw_tours.manage seed                # create tables + insert demo data (safe to re-run)
python -m sw_tours.manage seed --reset        # wipe rows first, then seed
python -m sw_tours.manage expire-now          # cancel expired unpaid bookings now (demo)
python -m sw_tours.manage create-director     # create/update director (prompts for password)
```

`create-director` also runs non-interactively when these environment variables
are set: `SW_DIRECTOR_NAME`, `SW_DIRECTOR_EMAIL`, `SW_DIRECTOR_PHONE`,
`SW_DIRECTOR_PASSWORD` (this is how the Docker entrypoint bootstraps it).

## Demo accounts (after `seed`)

- Customer: `traveler@example.com` / `traveler123` (owns the two seeded bookings)
- Director: the account you created with `create-director`. For the smoothest
  test run, use the credentials the end-to-end suites expect by default:

  ```bash
  python -m sw_tours.manage create-director --name "Test Director" \
      --email director@sevenwinds.travel --phone +639180000001   # password: director123
  ```

## Business rules (enforced on the server)

- The server calculates all prices and totals; values from the browser are ignored.
- Creating a booking and deducting slots is one transaction (no double-booking of the last slot).
- Cancelling returns slots once; restoring a cancelled booking needs enough free slots.
- 1 to 20 travelers per booking, one passenger record each.
- Adding/removing a passenger changes quantity and slots; blocked on paid or cancelled bookings; a booking keeps at least one passenger.
- Payment deadline is 3 days after booking. Expired unpaid Pending bookings are cancelled and their slots returned (checked on each relevant request).
- Revenue counts paid, non-cancelled bookings.
- Packages or departures with booking history cannot be deleted; they are deactivated instead.

## Demo payments

Payments are recorded for real but **no money moves** — there is no payment
gateway. The customer opens their invoice, clicks "Pay now", picks a method
(GCash / Card / Bank transfer, labels only) and a simulated result (Success /
Failed). The server takes the amount from the booking, never from the browser.
No card numbers, account numbers, PINs or OTPs are ever requested or stored.

- Success records the payment and marks the booking **Paid**; the booking
  status stays **Pending** until the Director confirms it.
- Failed records the attempt and leaves the booking **Unpaid**.
- Only the booking's owner can pay. Payment is refused if the booking is
  already Paid, Cancelled, or past its deadline. A double click cannot pay twice.
- The payment reference and date appear on the printable invoice; the Director
  sees the full payment history.
- Cancelling a paid booking is Director only. There are no real refunds.

The payment screen and invoice are both labelled **"Demo payment. No real charge."**

## Security

- Login, role and record ownership are checked on every protected endpoint.
- Secret key from the `SW_SECRET_KEY` environment variable; session cookies are
  HttpOnly and SameSite=Lax (Secure when `SW_COOKIE_SECURE=1`).
- CSRF protection via Flask-WTF; the frontend sends `X-CSRFToken` on every mutation.
- User input is HTML-escaped when rendered.
- Debug mode is off by default (`SW_DEBUG=0`).
- Flask serves only `css/`, `js/`, `assets/`, `nations/` and the HTML entry
  points. Source files (`.py`, `.env`, `schema.sql`, `tests/`, `instance/`)
  are never exposed as static files.

## Notes

- "Remember me" extends the session lifetime (30 days) instead of the default 1 day.
- The public pages still use `js/data.js` for their price estimates; those are
  static and not connected to the database by design (no redesign requested).
- The portal's package id is the nation name (e.g. `Mondstadt`), preserved so
  the existing artwork lookups keep working.
