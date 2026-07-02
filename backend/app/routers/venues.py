import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.user import User, UserRole
from app.models.venue import Venue, SeatCategory, VenueSeat
from app.schemas.venue import VenueCreate, VenueResponse
from app.core.deps import require_role, get_current_user

router = APIRouter(prefix="/api/venues", tags=["venues"])


@router.post("", response_model=VenueResponse, status_code=201)
async def create_venue(
    payload: VenueCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.admin)),
):
    venue = Venue(
        admin_id=admin.id,
        name=payload.name,
        address=payload.address,
        total_rows=payload.total_rows,
        total_columns=payload.total_columns,
    )
    db.add(venue)
    await db.flush()

    category_map: dict[str, SeatCategory] = {}
    for cat_name in payload.categories:
        cat = SeatCategory(venue_id=venue.id, name=cat_name)
        db.add(cat)
        await db.flush()
        category_map[cat_name] = cat

    for seat in payload.seats:
        if seat.category_name not in category_map:
            raise HTTPException(status_code=400, detail=f"Unknown category '{seat.category_name}' for seat {seat.row_label}{seat.seat_number}")
        db.add(VenueSeat(
            venue_id=venue.id,
            category_id=category_map[seat.category_name].id,
            row_label=seat.row_label,
            seat_number=seat.seat_number,
        ))

    await db.commit()

    result = await db.execute(
        select(Venue).options(selectinload(Venue.categories)).where(Venue.id == venue.id)
    )
    return result.scalar_one()


@router.get("", response_model=list[VenueResponse])
async def list_venues(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Venue).options(selectinload(Venue.categories)))
    return result.scalars().all()


@router.get("/{venue_id}", response_model=VenueResponse)
async def get_venue(venue_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(Venue).options(selectinload(Venue.categories)).where(Venue.id == venue_id)
    )
    venue = result.scalar_one_or_none()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    return venue
