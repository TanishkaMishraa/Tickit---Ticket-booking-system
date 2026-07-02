import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User, UserRole
from app.schemas.booking import WaitlistJoinRequest, WaitlistEntryResponse, BookingResponse
from app.core.deps import require_role
from app.services.waitlist_service import join_waitlist, convert_offer_to_booking
from app.services.booking_service import confirm_booking
from app.services.email_service import send_booking_confirmation_email

router = APIRouter(prefix="/api/waitlist", tags=["waitlist"])


@router.post("", response_model=WaitlistEntryResponse, status_code=201)
async def join(
    payload: WaitlistJoinRequest,
    db: AsyncSession = Depends(get_db),
    customer: User = Depends(require_role(UserRole.customer)),
):
    entry = await join_waitlist(db, payload.show_id, payload.category_id, customer.id)
    return entry


@router.post("/offer/{waitlist_entry_id}/complete", response_model=BookingResponse)
async def complete_offer(
    waitlist_entry_id: uuid.UUID,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
    customer: User = Depends(require_role(UserRole.customer)),
):
    """
    Converts a time-limited waitlist offer into a confirmed booking. The
    offer's seat was already put into 'held' status (owned by this
    customer) when the offer was created, so this reuses the normal
    booking-confirmation path rather than a separate code path.
    """
    try:
        entry = await convert_offer_to_booking(db, waitlist_entry_id, token, customer.id)
    except ValueError as e:
        raise HTTPException(status_code=410, detail=str(e))

    try:
        booking = await confirm_booking(db, entry.show_id, [entry.offered_seat_id], customer.id)
    except Exception:
        raise HTTPException(status_code=409, detail="Seat is no longer available")

    await send_booking_confirmation_email(booking, customer.email)
    return booking
