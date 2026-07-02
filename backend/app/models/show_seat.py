import uuid
import enum

from sqlalchemy import ForeignKey, UniqueConstraint, DateTime, Enum, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SeatStatus(str, enum.Enum):
    available = "available"
    held = "held"
    booked = "booked"


class ShowSeat(Base):
    """
    One row per seat, per show. This is the mirror table the seat map renders
    from. The Redis key `hold:{show_id}:{seat_id}` (SET NX EX) is the actual
    concurrency lock during the hold window — this table is kept in sync by
    the hold-service and the keyspace-expiry listener, and acts as a durable
    fallback / reporting view.
    """
    __tablename__ = "show_seats"
    __table_args__ = (
        UniqueConstraint("show_id", "venue_seat_id", name="uq_show_seat"),
        Index("idx_show_seats_show_status", "show_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    show_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shows.id", ondelete="CASCADE"))
    venue_seat_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("venue_seats.id"))
    status: Mapped[SeatStatus] = mapped_column(Enum(SeatStatus, name="seat_status"), default=SeatStatus.available)
    held_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    hold_expires_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), nullable=True)

    show = relationship("Show")
    venue_seat = relationship("VenueSeat")
