# Tickit

A movie/concert ticket booking platform with visual seat selection, TTL-based
seat holds with auto-release, a waitlist with automatic seat assignment on
cancellation, and QR-coded email tickets.

See `system_design.md` for the 800-word design write-up on seat holds,
concurrency, and the waitlist flow. See `backend/db/schema.sql` for the full
DB schema with inline design notes.

## Tech Stack

- **Backend:** FastAPI (async), PostgreSQL, Redis, SQLAlchemy 2.0 (async)
- **Frontend:** Plain HTML, CSS, and vanilla JavaScript (no framework, no build step)
- **Real-time:** WebSocket for live seat-map updates
- **Email:** Resend API (free tier) with QR code attachment
- **Auth:** JWT, role-based (customer / organiser / admin)

## Project Structure

```
ticket-booking-system/
├── backend/
│   ├── app/
│   │   ├── models/        # SQLAlchemy models
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   ├── routers/       # API endpoints
│   │   ├── services/      # seat_hold, booking, waitlist, email, qr, websocket logic
│   │   ├── listeners/     # Redis keyspace-expiry listener (separate process)
│   │   ├── core/          # auth/security dependencies
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── redis_client.py
│   │   └── main.py
│   ├── db/schema.sql
│   ├── requirements.txt
│   ├── .env.example
│   ├── Dockerfile
│   └── docker-compose.yml
├── frontend/
│   ├── index.html            # redirects to events.html
│   ├── login.html / register.html
│   ├── events.html           # browse/filter events
│   ├── show.html             # seat map, hold, checkout, waitlist join
│   ├── bookings.html         # booking history + cancel
│   ├── organiser.html        # create events/shows, view revenue
│   ├── admin.html            # create venues + seat layout
│   ├── waitlist-offer.html   # completes a time-limited waitlist offer (from email link)
│   ├── css/style.css
│   └── js/
│       ├── config.js          # API_URL / WS_URL — edit if backend isn't on localhost:8000
│       ├── api.js             # fetch wrapper with auth header injection
│       ├── auth.js            # session storage, role guards
│       ├── nav.js             # shared nav bar, rendered into #navbar on every page
│       └── <page>.js          # one file per HTML page, matching filename
└── system_design.md
```

No `npm install`, no bundler, no build step for the frontend — it's plain
static files. Open them via any static file server (or even directly as
`file://` for pages that don't need the WebSocket/fetch calls, though a real
HTTP server is recommended since some browsers restrict `fetch`/`WebSocket`
from `file://` origins).

## Setup Guide

### Option A — Docker Compose (recommended, backend)

```bash
cd backend
cp .env.example .env        # fill in RESEND_API_KEY if you want real emails
docker compose up --build
```

This starts Postgres (schema auto-applied from `db/schema.sql` on first boot),
Redis (with keyspace notifications enabled), the API server on `:8000`, and
the expiry-listener worker process.

### Option B — Manual local setup (backend)

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Postgres: create a DB, then apply the schema
psql -U postgres -c "CREATE DATABASE ticket_booking"
psql -U postgres -d ticket_booking -f db/schema.sql

# Redis: needs keyspace notifications enabled
redis-server --notify-keyspace-events Ex

cp .env.example .env   # edit DATABASE_URL / REDIS_URL if not using defaults

# Run the API
uvicorn app.main:app --reload

# In a second terminal, run the expiry listener (required for auto-release + waitlist advancement)
python -m app.listeners.expiry_listener
```

### Frontend

No build step — just serve the static files. Any of these work:

```bash
cd frontend

# Option 1: Python's built-in server
python3 -m http.server 5500

# Option 2: Node's http-server (npm install -g http-server)
http-server -p 5500

# Option 3: VS Code "Live Server" extension — right-click events.html > "Open with Live Server"
```

Before opening any page, check `js/config.js` — it defaults to
`API_URL: "http://localhost:8000"` and `WS_URL: "ws://localhost:8000"`, matching
the backend's default local port. Update these if your backend runs elsewhere.

Also make sure the backend's `CORS_ORIGINS` (in `backend/.env`) includes
whatever origin you're serving the frontend from (e.g. `http://localhost:5500`
for Python's http.server, `http://127.0.0.1:5500` for Live Server).

Visit `http://localhost:5500/events.html`. Register as `organiser` to create
events, or directly register/promote a user to `admin` in the DB to create
venues (admin signup is intentionally blocked via the API — promote manually
with `UPDATE users SET role = 'admin' WHERE email = '...'`).

### Typical flow to test end-to-end

1. Register an `admin` (promote via SQL), log in, create a venue with seat layout.
2. Register an `organiser`, create an event + show against that venue with per-category pricing.
3. Register a `customer`, browse events, open a show, select seats on the map, hold, confirm.
4. Check the console (`[email:dev-mode]` log) if `RESEND_API_KEY` isn't set — real emails require a Resend account.
5. Cancel a booking as the customer who made it; if another customer had joined the waitlist for that category, they'll receive an offer.

## Seat Hold & Waitlist Logic (summary)

**Hold:** `SET hold:{show_id}:{seat_id} NX EX <ttl>` in Redis is the atomic
lock — this single command is what prevents two customers from holding the
same seat simultaneously. Postgres `show_seats.status` mirrors this for
rendering. When the TTL lapses, Redis fires an expiry event that a background
listener catches to release the seat and broadcast the update over WebSocket.

**Booking:** Confirmation re-verifies Redis ownership, then locks the seat rows
in Postgres (`SELECT ... FOR UPDATE`) before inserting `booking_seats` rows. A
`UNIQUE` constraint on `booking_seats.show_seat_id` is the final backstop
against any race that slips past the first two layers.

**Waitlist:** FIFO per `(show_id, category_id)` via a `BIGSERIAL` position
column. On cancellation, the freed seat is offered — not released publicly —
to the earliest waiting entry, using the same Redis TTL/expiry mechanism as a
regular hold. If the offer lapses, the same listener advances to the next
person in line automatically.

Full detail in `system_design.md`.

## API Overview

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/auth/register` | Register (customer/organiser only) |
| POST | `/api/auth/login` | Login, returns JWT |
| GET | `/api/auth/me` | Current user |
| POST | `/api/venues` | Admin: create venue + seat layout |
| GET | `/api/venues` | List venues |
| POST | `/api/events` | Organiser: create event + show(s) + pricing |
| GET | `/api/events` | Browse/filter events |
| GET | `/api/events/organiser/my-events` | Organiser's own events |
| GET | `/api/shows/{show_id}/seats` | Seat map for a show |
| POST | `/api/shows/{show_id}/hold` | Hold seats (TTL) |
| DELETE | `/api/shows/{show_id}/hold/{seat_id}` | Release a held seat |
| POST | `/api/shows/{show_id}/book` | Confirm booking from a hold |
| GET | `/api/bookings/my-bookings` | Customer's booking history |
| POST | `/api/bookings/{id}/cancel` | Cancel a booking (triggers waitlist offer) |
| POST | `/api/waitlist` | Join waitlist for a category |
| POST | `/api/waitlist/offer/{id}/complete?token=` | Convert a time-limited offer into a booking |
| GET | `/api/organiser/events/{id}/revenue` | Booking summary & revenue per event |
| WS | `/ws/shows/{show_id}` | Real-time seat status updates |

Full interactive docs available at `http://localhost:8000/docs` (FastAPI's
auto-generated Swagger UI) once the backend is running.

## Deployment Notes

- **Backend:** Render or Railway both support Docker Compose-style multi-service
  deploys (API + worker + managed Postgres/Redis add-ons). Deploy the API and
  the expiry-listener as two separate services from the same image — the
  listener must run continuously and independently of API request handling.
- **Frontend:** Since it's plain static files, deploy to any static host —
  Vercel, Netlify, Render (static site), GitHub Pages, or an S3 bucket + CDN
  all work with zero configuration changes. Just update `js/config.js` to
  point `API_URL`/`WS_URL` at the deployed backend's HTTPS/WSS URLs, and add
  the deployed frontend's origin to the backend's `CORS_ORIGINS`.
- **Redis:** must support keyspace notifications — most managed free tiers
  (Render, Railway, Upstash) allow this via `redis-cli config set
  notify-keyspace-events Ex` if it isn't set at provisioning time.
