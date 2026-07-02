import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.show_seat import SeatStatus


class SeatMapEntry(BaseModel):
    show_seat_id: uuid.UUID
    row_label: str
    seat_number: int
    category_id: uuid.UUID
    category_name: str
    price: float
    status: SeatStatus

    class Config:
        from_attributes = True


class HoldRequest(BaseModel):
    show_seat_ids: list[uuid.UUID]


class HoldResponse(BaseModel):
    held_seat_ids: list[uuid.UUID]
    expires_at: datetime
    ttl_seconds: int


class BookingConfirmRequest(BaseModel):
    show_seat_ids: list[uuid.UUID]


class BookingSeatResponse(BaseModel):
    show_seat_id: uuid.UUID
    row_label: str
    seat_number: int
    price: float

    class Config:
        from_attributes = True


class BookingResponse(BaseModel):
    id: uuid.UUID
    booking_reference: str
    show_id: uuid.UUID
    status: str
    total_amount: float
    created_at: datetime
    seats: list[BookingSeatResponse]

    class Config:
        from_attributes = True


class WaitlistJoinRequest(BaseModel):
    show_id: uuid.UUID
    category_id: uuid.UUID


class WaitlistEntryResponse(BaseModel):
    id: uuid.UUID
    show_id: uuid.UUID
    category_id: uuid.UUID
    status: str
    position: int

    class Config:
        from_attributes = True
