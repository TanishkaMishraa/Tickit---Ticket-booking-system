# System Design Write-Up

## Seat Hold & TTL Mechanism

Every seat, for a given show, can be locked via a Redis key `hold:{show_id}:{seat_id}`,
set with `SET key value NX EX <ttl>` (default TTL: 600 seconds). `NX` means "set
only if the key doesn't already exist" — this is atomic within Redis's single-threaded
command execution, so it doubles as both the lock *and* the TTL mechanism in one
command, with no separate scheduler needed to "place" a hold.

Auto-release relies on Redis's native key expiry rather than a polling cron job.
Redis is configured with `notify-keyspace-events Ex`, which publishes an event on
the `__keyevent@0__:expired` channel the instant a key's TTL lapses. A dedicated
listener process subscribes to this channel and, on each expired `hold:` key,
updates the corresponding `show_seats` row back to `available` and broadcasts the
change over WebSocket so every viewer's seat map updates within roughly a second
of expiry — no client needs to poll, and no seat can sit "held" past its TTL due
to a missed sweep.

`show_seats` in Postgres is a *mirror*, not the source of truth for an active
hold. This separation matters: Redis gives near-instant atomic locking under
concurrent load, while Postgres gives durability and a queryable view for
rendering and reporting even if Redis were restarted mid-show. The two are kept
in sync at every hold/release/book transition, in the same service call that
touches Redis.

## Concurrency Prevention

The core guarantee is the atomicity of `SET NX`: if two customers request the
same seat within milliseconds of each other, Redis processes both commands
serially (it's single-threaded for command execution), so exactly one `SET`
succeeds and the other returns false immediately. No row lock, no retry loop,
no distributed lock library is needed for this layer — it's a property of how
Redis executes commands.

This is deliberately layered with a second, independent check at booking
confirmation time. When a customer confirms a hold into a booking, the backend
re-verifies Redis ownership of each seat, then opens a Postgres transaction and
re-fetches the seat rows with `SELECT ... FOR UPDATE`, blocking any concurrent
transaction from reading a stale status. Finally, `booking_seats.show_seat_id`
carries a `UNIQUE` constraint — the hard backstop. Even in the unlikely case
that both the Redis lock and the row lock were somehow bypassed (e.g. a bug,
a race introduced by future code changes), the second `INSERT` into
`booking_seats` for the same seat fails at the database level with an
`IntegrityError`, which the service catches and surfaces as "seat no longer
available" rather than silently double-booking. This defense-in-depth means no
single component failure can result in two confirmed bookings for one seat.

For multi-seat requests, holds are acquired one at a time in a loop; if any
seat in the batch fails to acquire, every seat already acquired in that same
request is immediately released, so a customer never ends up holding a partial,
unusable selection.

## Waitlist Auto-Assignment Flow

Waitlist entries are stored per `(show_id, category_id)` with a `BIGSERIAL`
`position` column, giving strict FIFO ordering without a separate counter
table or external queue service. When a booking is cancelled, each freed seat
triggers a lookup for the earliest `waiting` entry in that seat's category. If
one exists, the seat is *not* released to `available` — it's marked `held`
in the waitlisted customer's name, so it never reappears on the public seat
map during the offer window. This directly satisfies "seat is offered to the
next customer, not the general public."

## Time-Limited Offer Handling

An offer reuses the exact same TTL mechanism as a regular hold, deliberately,
to avoid maintaining two parallel expiry code paths. Two Redis keys are set
together at offer time: `offer:{waitlist_entry_id}` (tracks the offer itself)
and `hold:{show_id}:{seat_id}` (lets the offer flow reuse the standard booking-
confirmation endpoint unchanged, since that endpoint's ownership check expects
a `hold:` key). Both share the same TTL (default 900 seconds), so they expire
in lockstep.

The customer receives an email with a signed, single-use token embedded in the
offer link. If they complete the booking in time, `convert_offer_to_booking`
validates the token and customer identity, marks the entry `converted`, and
hands off to the normal `confirm_booking` path — no separate booking logic for
waitlist conversions.

If the offer TTL lapses unconverted, the same keyspace-expiry listener used for
regular holds catches the event, marks the entry `expired`, and recursively
calls the same offer-assignment function against the next `waiting` entry for
that category — advancing the queue automatically without any additional
scheduling infrastructure.
