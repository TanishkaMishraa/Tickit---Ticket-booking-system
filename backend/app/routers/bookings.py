import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.user import User, UserRole
from app.models.booking import Booking, BookingStatus
from app.schemas.booking import (
    HoldRequest, HoldResponse, BookingConfirmRequest, BookingResponse,
)
from app.core.deps import get_current_user, require_role
from app.services.seat_hold_service import hold_seats, release_hold, SeatUnavailableError
from app.services.booking_service import confirm_booking, cancel_booking
from app.services.email_service import send_booking_confirmation_email
from app.config import settings

router = APIRouter(prefix="/api", tags=["bookings"])


@router.post("/shows/{show_id}/hold", response_model=HoldResponse)
async def hold(
    show_id: uuid.UUID,
    payload: HoldRequest,
    db: AsyncSession = Depends(get_db),
    customer: User = Depends(require_role(UserRole.customer)),
):
    try:
        expires_at = await hold_seats(db, show_id, payload.show_seat_ids, customer.id)
    except SeatUnavailableError as e:
        raise HTTPException(status_code=409, detail=f"Seats already held or booked: {e.seat_ids}")

    return HoldResponse(
        held_seat_ids=payload.show_seat_ids,
        expires_at=expires_at,
        ttl_seconds=settings.SEAT_HOLD_TTL_SECONDS,
    )


@router.delete("/shows/{show_id}/hold/{seat_id}", status_code=204)
async def release(
    show_id: uuid.UUID,
    seat_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    customer: User = Depends(require_role(UserRole.customer)),
):
    """Explicit release — called when a customer removes a seat from selection or abandons checkout client-side."""
    await release_hold(db, show_id, seat_id)


@router.post("/shows/{show_id}/book", response_model=BookingResponse, status_code=201)
async def book(
    show_id: uuid.UUID,
    payload: BookingConfirmRequest,
    db: AsyncSession = Depends(get_db),
    customer: User = Depends(require_role(UserRole.customer)),
):
    try:
        booking = await confirm_booking(db, show_id, payload.show_seat_ids, customer.id)
    except SeatUnavailableError as e:
        raise HTTPException(status_code=409, detail=f"Seats no longer available: {e.seat_ids}")

    await send_booking_confirmation_email(booking, customer.email)
    return booking


@router.get("/bookings/my-bookings", response_model=list[BookingResponse])
async def my_bookings(db: AsyncSession = Depends(get_db), customer: User = Depends(get_current_user)):
    result = await db.execute(
        select(Booking)
        .options(selectinload(Booking.seats))
        .where(Booking.customer_id == customer.id)
        .order_by(Booking.created_at.desc())
    )
    return result.scalars().all()


@router.post("/bookings/{booking_id}/cancel", response_model=BookingResponse)
async def cancel(booking_id: uuid.UUID, db: AsyncSession = Depends(get_db), customer: User = Depends(get_current_user)):
    result = await db.execute(
        select(Booking).options(selectinload(Booking.seats)).where(Booking.id == booking_id)
    )
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.customer_id != customer.id:
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.status == BookingStatus.cancelled:
        raise HTTPException(status_code=400, detail="Booking already cancelled")

    await cancel_booking(db, booking)
    await db.refresh(booking, attribute_names=["seats"])
    return booking
