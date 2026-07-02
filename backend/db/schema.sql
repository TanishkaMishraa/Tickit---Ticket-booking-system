-- ============================================================
-- Ticket Booking System — PostgreSQL Schema
-- ============================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";  -- needed for gen_random_uuid()

-- ---------- USERS & ROLES ----------

CREATE TYPE user_role AS ENUM ('customer', 'organiser', 'admin');

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(255) UNIQUE NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    full_name       VARCHAR(255) NOT NULL,
    role            user_role NOT NULL DEFAULT 'customer',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- VENUES & SEAT LAYOUT ----------

CREATE TABLE venues (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    admin_id        UUID NOT NULL REFERENCES users(id),
    name            VARCHAR(255) NOT NULL,
    address         TEXT,
    total_rows      INT NOT NULL,
    total_columns   INT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Seat categories are venue-specific (e.g. Premium/Standard pricing tiers differ per venue)
CREATE TABLE seat_categories (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_id        UUID NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    name            VARCHAR(100) NOT NULL,          -- e.g. 'Premium', 'Standard'
    UNIQUE (venue_id, name)
);

-- The physical seat layout — one row per physical seat in a venue, category-tagged
CREATE TABLE venue_seats (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_id        UUID NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    category_id     UUID NOT NULL REFERENCES seat_categories(id),
    row_label       VARCHAR(10) NOT NULL,           -- 'A', 'B', ...
    seat_number     INT NOT NULL,
    UNIQUE (venue_id, row_label, seat_number)
);

-- ---------- EVENTS & SHOWS ----------

CREATE TABLE events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organiser_id    UUID NOT NULL REFERENCES users(id),
    title           VARCHAR(255) NOT NULL,
    description     TEXT,
    event_type      VARCHAR(50) NOT NULL,           -- 'movie' | 'concert'
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A "show" = one instance of an event at a venue, date, and time
CREATE TABLE shows (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id        UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    venue_id        UUID NOT NULL REFERENCES venues(id),
    show_date       DATE NOT NULL,
    show_time       TIME NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Per-category pricing, per show (same venue category, different show may price differently)
CREATE TABLE show_category_pricing (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    show_id         UUID NOT NULL REFERENCES shows(id) ON DELETE CASCADE,
    category_id     UUID NOT NULL REFERENCES seat_categories(id),
    price           NUMERIC(10,2) NOT NULL,
    UNIQUE (show_id, category_id)
);

-- ---------- PER-SHOW SEAT STATUS ----------

CREATE TYPE seat_status AS ENUM ('available', 'held', 'booked');

-- One row per seat, per show. This is the table your seat map renders from.
-- Redis is the source of truth for *active holds* (with TTL); this column is
-- the durable/eventually-consistent mirror used for rendering and as a
-- fallback consistency check (SELECT ... FOR UPDATE) at booking time.
CREATE TABLE show_seats (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    show_id         UUID NOT NULL REFERENCES shows(id) ON DELETE CASCADE,
    venue_seat_id   UUID NOT NULL REFERENCES venue_seats(id),
    status          seat_status NOT NULL DEFAULT 'available',
    held_by         UUID REFERENCES users(id),       -- null unless status = 'held'
    hold_expires_at TIMESTAMPTZ,                      -- mirrors the Redis TTL, for admin visibility/debugging
    UNIQUE (show_id, venue_seat_id)
);

CREATE INDEX idx_show_seats_show_status ON show_seats(show_id, status);

-- ---------- BOOKINGS ----------

CREATE TYPE booking_status AS ENUM ('confirmed', 'cancelled');

CREATE TABLE bookings (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_reference   VARCHAR(20) UNIQUE NOT NULL,     -- encoded in the QR code
    customer_id         UUID NOT NULL REFERENCES users(id),
    show_id             UUID NOT NULL REFERENCES shows(id),
    status              booking_status NOT NULL DEFAULT 'confirmed',
    total_amount        NUMERIC(10,2) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at        TIMESTAMPTZ
);

-- Which seats belong to which booking (a booking can cover multiple seats)
CREATE TABLE booking_seats (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id      UUID NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    show_seat_id    UUID NOT NULL REFERENCES show_seats(id),
    price           NUMERIC(10,2) NOT NULL,          -- snapshot of price at booking time
    UNIQUE (show_seat_id)                             -- a seat can only belong to one active booking
);

-- ---------- WAITLIST ----------

CREATE TYPE waitlist_status AS ENUM ('waiting', 'offered', 'expired', 'converted', 'cancelled');

CREATE TABLE waitlist_entries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    show_id         UUID NOT NULL REFERENCES shows(id) ON DELETE CASCADE,
    category_id     UUID NOT NULL REFERENCES seat_categories(id),
    customer_id     UUID NOT NULL REFERENCES users(id),
    status          waitlist_status NOT NULL DEFAULT 'waiting',
    position         BIGSERIAL,                       -- monotonically increasing -> FIFO order within (show_id, category_id)
    offered_seat_id  UUID REFERENCES show_seats(id),   -- set when status = 'offered'
    offer_token      VARCHAR(64),                      -- signed token embedded in the offer email link
    offer_expires_at TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_waitlist_queue ON waitlist_entries(show_id, category_id, status, position);

-- ============================================================
-- Design notes
-- ============================================================
-- 1. show_seats.status is a *mirror*, not the source of truth for holds.
--    Redis key `hold:{show_id}:{seat_id}` (SET NX EX) is the real lock.
--    A keyspace-notification listener updates show_seats.status on
--    hold/release/expiry so the table stays consistent for rendering
--    and reporting even if Redis is flushed/restarted.
--
-- 2. booking_seats.show_seat_id UNIQUE enforces, at the DB level, that
--    a seat can never appear in two live bookings — this is the
--    belt-and-suspenders check alongside the Redis NX lock.
--
-- 3. waitlist_entries.position via BIGSERIAL gives strict FIFO ordering
--    without needing a separate sequence table per (show_id, category_id).
--
-- 4. Cancelling a booking: set bookings.status = 'cancelled', delete the
--    corresponding booking_seats row (or mark it inactive), set
--    show_seats.status back to 'available' UNLESS a waitlist entry exists
--    for that category — in which case the background job immediately
--    creates an 'offered' waitlist_entries row + Redis offer-TTL key
--    instead of releasing the seat to the public seat map.
