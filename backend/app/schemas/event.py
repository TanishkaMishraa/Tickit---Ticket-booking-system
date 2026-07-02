import uuid
from datetime import date, time

from pydantic import BaseModel


class ShowPricingInput(BaseModel):
    category_id: uuid.UUID
    price: float


class ShowCreate(BaseModel):
    venue_id: uuid.UUID
    show_date: date
    show_time: time
    pricing: list[ShowPricingInput]


class EventCreate(BaseModel):
    title: str
    description: str | None = None
    event_type: str  # 'movie' | 'concert'
    shows: list[ShowCreate] = []


class ShowResponse(BaseModel):
    id: uuid.UUID
    venue_id: uuid.UUID
    show_date: date
    show_time: time

    class Config:
        from_attributes = True


class EventResponse(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    event_type: str
    shows: list[ShowResponse] = []

    class Config:
        from_attributes = True
