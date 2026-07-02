"""
Seat hold service.

Concurrency protection strategy:
- Each seat, for a given show, is locked via a Redis key `hold:{show_id}:{seat_id}`
  set with `SET key value NX EX <ttl>`.
- `NX` (set-if-not-exists) is atomic at the single-command level in Redis, which
  is what actually prevents two customers from acquiring the same seat at once —
  no application-side locking, no database transaction needed for the race itself.
- If the SET succeeds, the caller owns the hold. If it fails (key already exists),
  someone else holds it, and we roll back any seats already acquired in this
  request so a partial multi-seat hold never happens.
- `show_seats.status` in Postgres is a mirror, updated after the Redis lock is
  acquired, so the seat map can be rendered without hitting Redis per-seat and
  so the state survives a Redis restart.
- A `SELECT ... FOR UPDATE` check at booking-confirmation time is the second
  layer of defense: even if the Redis layer were somehow bypassed, the DB
  transaction plus the UNIQUE constraint on booking_seats.show_seat_id prevents
  a double-booked seat from ever being persisted.
"""
import uuid
from datetime import datetime, timezone, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.redis_client import redis_client, hold_key
from app.models.show_seat import ShowSeat, SeatStatus
from app.services.ws_manager import broadcast_seat_update


class SeatUnavailableError(Exception):
    def __init__(self, seat_ids: list[uuid.UUID]):
        self.seat_ids = seat_ids
        super().__init__(f"Seats already held or booked: {seat_ids}")


async def hold_seats(
    db: AsyncSession,
    show_id: uuid.UUID,
    seat_ids: list[uuid.UUID],
    customer_id: uuid.UUID,
) -> datetime:
    """
    Attempts to atomically hold every seat in seat_ids. If any seat is
    unavailable, all acquired Redis locks from this call are released
    (rolled back) and SeatUnavailableError is raised — an all-or-nothing hold.
    """
    ttl = settings.SEAT_HOLD_TTL_SECONDS
    acquired: list[uuid.UUID] = []
    failed: list[uuid.UUID] = []

    for seat_id in seat_ids:
        key = hold_key(str(show_id), str(seat_id))
        # SET NX EX — atomic acquire-or-fail. This single command is the
        # entire concurrency guarantee; two simultaneous requests for the
        # same seat cannot both receive True here.
        ok = await redis_client.set(key, str(customer_id), nx=True, ex=ttl)
        if ok:
            acquired.append(seat_id)
        else:
            failed.append(seat_id)
            break  # stop early; we're rolling back the whole request anyway

    if failed:
        # Roll back whatever we acquired in this request so a failed
        # multi-seat hold never leaves a partial hold behind.
        for seat_id in acquired:
            await redis_client.delete(hold_key(str(show_id), str(seat_id)))
        raise SeatUnavailableError(failed)

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)

    # Mirror the hold into Postgres for seat-map rendering / reporting.
    result = await db.execute(
        select(ShowSeat).where(ShowSeat.id.in_(seat_ids), ShowSeat.show_id == show_id)
    )
    show_seats = result.scalars().all()
    for seat in show_seats:
        seat.status = SeatStatus.held
        seat.held_by = customer_id
        seat.hold_expires_at = expires_at
    await db.commit()

    for seat_id in seat_ids:
        await broadcast_seat_update(show_id, seat_id, SeatStatus.held.value)

    return expires_at


async def release_hold(db: AsyncSession, show_id: uuid.UUID, seat_id: uuid.UUID) -> None:
    """Releases a single seat's hold — used on explicit cancel/abandon and by the expiry listener."""
    await redis_client.delete(hold_key(str(show_id), str(seat_id)))

    result = await db.execute(
        select(ShowSeat).where(ShowSeat.id == seat_id, ShowSeat.show_id == show_id)
    )
    seat = result.scalar_one_or_none()
    if seat and seat.status == SeatStatus.held:
        seat.status = SeatStatus.available
        seat.held_by = None
        seat.hold_expires_at = None
        await db.commit()
        await broadcast_seat_update(show_id, seat_id, SeatStatus.available.value)


async def verify_hold_owner(show_id: uuid.UUID, seat_id: uuid.UUID, customer_id: uuid.UUID) -> bool:
    """Confirms the given customer still owns the Redis hold for this seat (called at booking-confirm time)."""
    key = hold_key(str(show_id), str(seat_id))
    holder = await redis_client.get(key)
    return holder == str(customer_id)
