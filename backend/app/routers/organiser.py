import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.database import get_db
from app.models.user import User, UserRole
from app.models.event import Event, Show
from app.models.booking import Booking, BookingSeat, BookingStatus
from app.core.deps import require_role

router = APIRouter(prefix="/api/organiser", tags=["organiser"])


class ShowRevenue(BaseModel):
    show_id: uuid.UUID
    show_date: str
    tickets_sold: int
    revenue: float


class EventRevenueSummary(BaseModel):
    event_id: uuid.UUID
    title: str
    total_tickets_sold: int
    total_revenue: float
    shows: list[ShowRevenue]


@router.get("/events/{event_id}/revenue", response_model=EventRevenueSummary)
async def event_revenue(
    event_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    organiser: User = Depends(require_role(UserRole.organiser)),
):
    event_result = await db.execute(select(Event).where(Event.id == event_id))
    event = event_result.scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if event.organiser_id != organiser.id:
        raise HTTPException(status_code=403, detail="Not your event")

    shows_result = await db.execute(select(Show).where(Show.event_id == event_id))
    shows = shows_result.scalars().all()

    show_summaries = []
    total_tickets = 0
    total_revenue = 0.0

    for show in shows:
        agg_result = await db.execute(
            select(func.count(BookingSeat.id), func.coalesce(func.sum(BookingSeat.price), 0))
            .join(Booking, Booking.id == BookingSeat.booking_id)
            .where(Booking.show_id == show.id, Booking.status == BookingStatus.confirmed)
        )
        count, revenue = agg_result.one()
        show_summaries.append(ShowRevenue(
            show_id=show.id,
            show_date=str(show.show_date),
            tickets_sold=count,
            revenue=float(revenue),
        ))
        total_tickets += count
        total_revenue += float(revenue)

    return EventRevenueSummary(
        event_id=event.id,
        title=event.title,
        total_tickets_sold=total_tickets,
        total_revenue=total_revenue,
        shows=show_summaries,
    )
