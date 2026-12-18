-- Seven Winds Travel & Tours -- SQLite schema
-- Foreign keys are enforced at runtime (PRAGMA foreign_keys = ON in db.connect()).

-- Accounts. role is customer or director.
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    phone         TEXT    NOT NULL CHECK (phone GLOB '+639[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]'),
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('customer', 'director')),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Tour packages. id is the nation name (TEXT primary key) so the existing
-- frontend artwork lookups keep working.
CREATE TABLE IF NOT EXISTS packages (
    id          TEXT PRIMARY KEY,
    name        TEXT    NOT NULL,
    days        INTEGER NOT NULL CHECK (days >= 1),
    price       INTEGER NOT NULL CHECK (price >= 0),  -- whole pesos
    description TEXT    NOT NULL DEFAULT '',
    image       TEXT    NOT NULL DEFAULT '',
    stops       TEXT    NOT NULL DEFAULT '',          -- comma separated
    active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

-- Scheduled departures of a package.
CREATE TABLE IF NOT EXISTS departures (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    package_id       TEXT    NOT NULL REFERENCES packages(id) ON DELETE RESTRICT,
    date             TEXT    NOT NULL,               -- YYYY-MM-DD
    available_slots  INTEGER NOT NULL DEFAULT 0 CHECK (available_slots >= 0),
    active           INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_departures_package ON departures(package_id);

-- A booking reserves slots on one departure for one customer.
CREATE TABLE IF NOT EXISTS bookings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    reference      TEXT    NOT NULL UNIQUE,           -- SW-XXXXXX
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    departure_id   INTEGER NOT NULL REFERENCES departures(id) ON DELETE RESTRICT,
    quantity       INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 20),
    unit_price     INTEGER NOT NULL CHECK (unit_price >= 0),  -- frozen at booking time
    status         TEXT    NOT NULL DEFAULT 'Pending'
                   CHECK (status IN ('Pending', 'Confirmed', 'Cancelled')),
    payment_status TEXT    NOT NULL DEFAULT 'Unpaid'
                   CHECK (payment_status IN ('Unpaid', 'Paid')),
    deadline       TEXT    NOT NULL,                  -- YYYY-MM-DD HH:MM:SS
    created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_bookings_user ON bookings(user_id);
CREATE INDEX IF NOT EXISTS idx_bookings_departure ON bookings(departure_id);
CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings(status);

-- One row per traveler on a booking (quantity == count of passengers).
CREATE TABLE IF NOT EXISTS passengers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id  INTEGER NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
    name        TEXT    NOT NULL,
    birth_date  TEXT    NOT NULL                       -- YYYY-MM-DD
);
CREATE INDEX IF NOT EXISTS idx_passengers_booking ON passengers(booking_id);

-- Demo payments. No real money moves; method/result are labels only.
CREATE TABLE IF NOT EXISTS payments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id  INTEGER NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
    reference   TEXT    NOT NULL UNIQUE,               -- PAY-XXXXXX
    amount      INTEGER NOT NULL CHECK (amount >= 0),
    method      TEXT    NOT NULL CHECK (method IN ('GCash', 'Card', 'Bank transfer')),
    result      TEXT    NOT NULL CHECK (result IN ('Success', 'Failed')),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_payments_booking ON payments(booking_id);
