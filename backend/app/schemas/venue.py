import uuid

from pydantic import BaseModel


class SeatCategoryCreate(BaseModel):
    name: str


class SeatCategoryResponse(BaseModel):
    id: uuid.UUID
    name: str

    class Config:
        from_attributes = True


class VenueSeatCreate(BaseModel):
    category_name: str
    row_label: str
    seat_number: int


class VenueCreate(BaseModel):
    name: str
    address: str | None = None
    total_rows: int
    total_columns: int
    categories: list[str]              # e.g. ["Premium", "Standard"]
    seats: list[VenueSeatCreate]        # full seat layout, category assigned per seat


class VenueResponse(BaseModel):
    id: uuid.UUID
    name: str
    address: str | None
    total_rows: int
    total_columns: int
    categories: list[SeatCategoryResponse]

    class Config:
        from_attributes = True
