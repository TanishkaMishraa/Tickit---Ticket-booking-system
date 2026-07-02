"""
Booking confirmation.

This is the second (and final) concurrency checkpoint. By the time this runs,
the caller already holds the Redis lock on each seat (acquired via
seat_hold_service.hold_seats). Confirming a booking:

  1. Re-verifies the caller still owns each Redis hold (it may have expired
     mid-checkout — e.g. a slow payment step).
  2. Opens a DB transaction and re-fetches each ShowSeat row with
     `SELECT ... FOR UPDATE`, so no other transaction can concurrently flip
     its status while this one is committing.
  3. Inserts BookingSeat rows — the UNIQUE constraint on show_seat_id is the
     hard backstop: if two transactions somehow both got this far for the
     same seat, only one INSERT succeeds and the other raises an
     IntegrityError, which we catch and surface as SeatUnavailableError.
  4. Deletes the Redis hold keys (booking supersedes the hold).
"""
import uuid
import secrets
import string

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.show_seat import ShowSeat, SeatStatus
from app.models.booking import Booking, BookingSeat, BookingStatus
from app.models.event import Show, ShowCategoryPricing
from app.redis_client import redis_client, hold_key
from app.services.seat_hold_service import verify_hold_owner, SeatUnavailableError
from app.services.ws_manager import broadcast_seat_update


def _generate_booking_reference() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "TKT-" + "".join(secrets.choice(alphabet) for _ in range(8))


async def confirm_booking(
    db: AsyncSession,
    show_id: uuid.UUID,
    seat_ids: list[uuid.UUID],
    customer_id: uuid.UUID,
) -> Booking:
    # Step 1: re-verify Redis ownership before touching the DB.
    for seat_id in seat_ids:
        if not await verify_hold_owner(show_id, seat_id, customer_id):
            raise SeatUnavailableError([seat_id])

    # Step 2: lock the rows for the duration of this transaction.
    result = await db.execute(
        select(ShowSeat)
        .options(selectinload(ShowSeat.venue_seat))
        .where(ShowSeat.id.in_(seat_ids), ShowSeat.show_id == show_id)
        .with_for_update()
    )
    show_seats = {s.id: s for s in result.scalars().all()}

    unavailable = [sid for sid in seat_ids if show_seats.get(sid) is None or show_seats[sid].status == SeatStatus.booked]
    if unavailable:
        raise SeatUnavailableError(unavailable)

    # Pull pricing per category for this show.
    pricing_result = await db.execute(
        select(ShowCategoryPricing).where(ShowCategoryPricing.show_id == show_id)
    )
    price_by_category = {p.category_id: float(p.price) for p in pricing_result.scalars().all()}

    total = 0.0
    booking = Booking(
        booking_reference=_generate_booking_reference(),
        customer_id=customer_id,
        show_id=show_id,
        status=BookingStatus.confirmed,
        total_amount=0,  # set after computing seat prices below
    )
    db.add(booking)
    await db.flush()  # get booking.id without committing

    try:
        for seat_id in seat_ids:
            seat = show_seats[seat_id]
            category_id = seat.venue_seat.category_id if seat.venue_seat else None
            price = price_by_category.get(category_id, 0.0)
            total += price

            seat.status = SeatStatus.booked
            seat.held_by = None
            seat.hold_expires_at = None

            db.add(BookingSeat(booking_id=booking.id, show_seat_id=seat_id, price=price))

        booking.total_amount = total
        await db.commit()
    except IntegrityError:
        # UNIQUE constraint on booking_seats.show_seat_id caught a race that
        # slipped past the Redis + row-lock checks above.
        await db.rollback()
        raise SeatUnavailableError(seat_ids)

    # Step 4: booking is durable now — release the Redis holds.
    for seat_id in seat_ids:
        await redis_client.delete(hold_key(str(show_id), str(seat_id)))
        await broadcast_seat_update(show_id, seat_id, SeatStatus.booked.value)

    await db.refresh(booking, attribute_names=["seats"])
    return booking


async def cancel_booking(db: AsyncSession, booking: Booking) -> None:
    from datetime import datetime, timezone
    from app.services.waitlist_service import offer_to_next_in_waitlist

    booking.status = BookingStatus.cancelled
    booking.cancelled_at = datetime.now(timezone.utc)

    result = await db.execute(
        select(ShowSeat).where(ShowSeat.id.in_([bs.show_seat_id for bs in booking.seats]))
    )
    show_seats = result.scalars().all()

    for seat in show_seats:
        # Don't release straight to 'available' — check the waitlist first.
        # If someone is waiting for this seat's category, the seat goes
        # directly into an 'offered' state instead of appearing on the
        # public seat map, per the spec's cancellation -> waitlist flow.
        offered = await offer_to_next_in_waitlist(db, seat)
        if not offered:
            seat.status = SeatStatus.available
            seat.held_by = None
            seat.hold_expires_at = None

    await db.commit()

    for seat in show_seats:
        await broadcast_seat_update(seat.show_id, seat.id, seat.status.value)
