"""
Waitlist auto-assignment and time-limited offer flow.

- waitlist_entries.position (BIGSERIAL) gives strict FIFO order per
  (show_id, category_id) without a separate counter table.
- When a booking is cancelled, offer_to_next_in_waitlist() is called for
  each freed seat. If a 'waiting' entry exists for that seat's category,
  the earliest one is popped, the seat is marked 'held' in its favor (not
  'available' — it's not shown on the public seat map during the offer
  window), and a Redis key `offer:{waitlist_entry_id}` is set with the
  offer TTL. The same keyspace-expiry mechanism used for regular seat
  holds handles the "did they respond in time" question, so there's one
  TTL/expiry code path for both holds and waitlist offers, not two.
- If the offer expires unconverted, the listener advances to the next
  entry in the queue for that category and re-offers the same seat.
"""
import uuid
import secrets
from datetime import datetime, timezone, timedelta

from sqlalchemy import select

from app.config import settings
from app.redis_client import redis_client, offer_key, hold_key
from app.models.show_seat import ShowSeat, SeatStatus
from app.models.waitlist import WaitlistEntry, WaitlistStatus


async def join_waitlist(db, show_id: uuid.UUID, category_id: uuid.UUID, customer_id: uuid.UUID) -> WaitlistEntry:
    entry = WaitlistEntry(
        show_id=show_id,
        category_id=category_id,
        customer_id=customer_id,
        status=WaitlistStatus.waiting,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry


async def offer_to_next_in_waitlist(db, freed_seat: ShowSeat) -> bool:
    """
    Called when a seat is freed (cancellation). If someone is waiting for
    this seat's category on this show, pop the earliest entry and offer
    them this specific seat. Returns True if an offer was created (seat
    should NOT be released to 'available'), False otherwise.
    """
    category_id = freed_seat.venue_seat.category_id if freed_seat.venue_seat else None
    if category_id is None:
        return False

    result = await db.execute(
        select(WaitlistEntry)
        .where(
            WaitlistEntry.show_id == freed_seat.show_id,
            WaitlistEntry.category_id == category_id,
            WaitlistEntry.status == WaitlistStatus.waiting,
        )
        .order_by(WaitlistEntry.position.asc())
        .limit(1)
    )
    entry = result.scalar_one_or_none()
    if entry is None:
        return False

    ttl = settings.WAITLIST_OFFER_TTL_SECONDS
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)

    entry.status = WaitlistStatus.offered
    entry.offered_seat_id = freed_seat.id
    entry.offer_token = token
    entry.offer_expires_at = expires_at

    # Seat is reserved for this customer during the offer window — not
    # public-available, not yet booked.
    freed_seat.status = SeatStatus.held
    freed_seat.held_by = entry.customer_id
    freed_seat.hold_expires_at = expires_at

    await db.commit()

    # Same TTL mechanism as a regular seat hold: when this key expires,
    # the keyspace-notification listener advances the queue.
    await redis_client.set(offer_key(str(entry.id)), token, ex=ttl)

    # Also acquire the seat's normal hold: key in the offered customer's
    # name. This lets convert_offer_to_booking() reuse the standard
    # confirm_booking() path unchanged — its Redis ownership check
    # (verify_hold_owner) expects a hold: key to exist, not just the
    # offer: key. Both TTLs are set together so they expire in lockstep.
    await redis_client.set(hold_key(str(freed_seat.show_id), str(freed_seat.id)), str(entry.customer_id), ex=ttl)

    from app.services.email_service import send_waitlist_offer_email
    await send_waitlist_offer_email(entry, freed_seat)

    return True


async def expire_offer_and_advance(db, waitlist_entry_id: uuid.UUID) -> None:
    """Called by the Redis keyspace-expiry listener when an offer TTL lapses unconverted."""
    result = await db.execute(select(WaitlistEntry).where(WaitlistEntry.id == waitlist_entry_id))
    entry = result.scalar_one_or_none()
    if entry is None or entry.status != WaitlistStatus.offered:
        return  # already converted or cancelled — nothing to do

    entry.status = WaitlistStatus.expired

    seat_result = await db.execute(select(ShowSeat).where(ShowSeat.id == entry.offered_seat_id))
    seat = seat_result.scalar_one_or_none()

    await db.commit()

    if seat:
        # Recursively offer to the next person in line for this category.
        await offer_to_next_in_waitlist(db, seat)


async def convert_offer_to_booking(db, waitlist_entry_id: uuid.UUID, token: str, customer_id: uuid.UUID) -> WaitlistEntry:
    result = await db.execute(select(WaitlistEntry).where(WaitlistEntry.id == waitlist_entry_id))
    entry = result.scalar_one_or_none()

    if (
        entry is None
        or entry.status != WaitlistStatus.offered
        or entry.offer_token != token
        or entry.customer_id != customer_id
        or entry.offer_expires_at < datetime.now(timezone.utc)
    ):
        raise ValueError("Offer is invalid or has expired")

    entry.status = WaitlistStatus.converted
    await db.commit()
    await redis_client.delete(offer_key(str(entry.id)))
    return entry
