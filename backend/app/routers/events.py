import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.user import User, UserRole
from app.models.event import Event, Show, ShowCategoryPricing
from app.models.venue import VenueSeat
from app.models.show_seat import ShowSeat, SeatStatus
from app.schemas.event import EventCreate, EventResponse
from app.core.deps import require_role, get_current_user

router = APIRouter(prefix="/api/events", tags=["events"])


@router.post("", response_model=EventResponse, status_code=201)
async def create_event(
    payload: EventCreate,
    db: AsyncSession = Depends(get_db),
    organiser: User = Depends(require_role(UserRole.organiser)),
):
    event = Event(
        organiser_id=organiser.id,
        title=payload.title,
        description=payload.description,
        event_type=payload.event_type,
    )
    db.add(event)
    await db.flush()

    for show_input in payload.shows:
        show = Show(
            event_id=event.id,
            venue_id=show_input.venue_id,
            show_date=show_input.show_date,
            show_time=show_input.show_time,
        )
        db.add(show)
        await db.flush()

        for pricing in show_input.pricing:
            db.add(ShowCategoryPricing(show_id=show.id, category_id=pricing.category_id, price=pricing.price))

        # Generate a show_seats row for every physical seat in the venue —
        # this is what the seat map renders from and what hold/booking
        # logic operates on.
        seats_result = await db.execute(select(VenueSeat).where(VenueSeat.venue_id == show_input.venue_id))
        for venue_seat in seats_result.scalars().all():
            db.add(ShowSeat(show_id=show.id, venue_seat_id=venue_seat.id, status=SeatStatus.available))

    await db.commit()

    result = await db.execute(
        select(Event).options(selectinload(Event.shows)).where(Event.id == event.id)
    )
    return result.scalar_one()


@router.get("", response_model=list[EventResponse])
async def list_events(
    event_type: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Event).options(selectinload(Event.shows))
    if event_type:
        query = query.where(Event.event_type == event_type)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(event_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Event).options(selectinload(Event.shows)).where(Event.id == event_id)
    )
    event = result.scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


@router.get("/organiser/my-events", response_model=list[EventResponse])
async def my_events(
    db: AsyncSession = Depends(get_db),
    organiser: User = Depends(require_role(UserRole.organiser)),
):
    result = await db.execute(
        select(Event).options(selectinload(Event.shows)).where(Event.organiser_id == organiser.id)
    )
    return result.scalars().all()
