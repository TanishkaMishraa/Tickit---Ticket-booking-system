import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.user import User
from app.models.show_seat import ShowSeat
from app.models.venue import VenueSeat
from app.models.event import ShowCategoryPricing
from app.schemas.booking import SeatMapEntry
from app.core.deps import get_current_user

router = APIRouter(prefix="/api/shows", tags=["seats"])


@router.get("/{show_id}/seats", response_model=list[SeatMapEntry])
async def get_seat_map(show_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """
    Returns the full seat map for a show. This reads from show_seats (the
    Postgres mirror), not Redis directly — Redis holds are always reflected
    here because every hold/release path updates show_seats.status in the
    same operation that touches Redis.
    """
    result = await db.execute(
        select(ShowSeat)
        .options(selectinload(ShowSeat.venue_seat).selectinload(VenueSeat.category))
        .where(ShowSeat.show_id == show_id)
    )
    show_seats = result.scalars().all()
    if not show_seats:
        raise HTTPException(status_code=404, detail="Show not found or has no seat map")

    pricing_result = await db.execute(select(ShowCategoryPricing).where(ShowCategoryPricing.show_id == show_id))
    price_by_category = {p.category_id: float(p.price) for p in pricing_result.scalars().all()}

    entries = []
    for seat in show_seats:
        vs = seat.venue_seat
        entries.append(SeatMapEntry(
            show_seat_id=seat.id,
            row_label=vs.row_label,
            seat_number=vs.seat_number,
            category_id=vs.category_id,
            category_name=vs.category.name,
            price=price_by_category.get(vs.category_id, 0.0),
            status=seat.status,
        ))
    return entries
