import uuid

from sqlalchemy import String, Text, Date, Time, Numeric, ForeignKey, UniqueConstraint, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Event(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organiser_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # 'movie' | 'concert'
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

    shows = relationship("Show", back_populates="event", cascade="all, delete-orphan")


class Show(Base):
    __tablename__ = "shows"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"))
    venue_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("venues.id"), nullable=False)
    show_date: Mapped["Date"] = mapped_column(Date, nullable=False)
    show_time: Mapped["Time"] = mapped_column(Time, nullable=False)
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

    event = relationship("Event", back_populates="shows")
    venue = relationship("Venue")
    pricing = relationship("ShowCategoryPricing", back_populates="show", cascade="all, delete-orphan")


class ShowCategoryPricing(Base):
    __tablename__ = "show_category_pricing"
    __table_args__ = (UniqueConstraint("show_id", "category_id", name="uq_show_category_price"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    show_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shows.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("seat_categories.id"))
    price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)

    show = relationship("Show", back_populates="pricing")
    category = relationship("SeatCategory")
