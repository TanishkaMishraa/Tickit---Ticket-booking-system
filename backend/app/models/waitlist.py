import uuid
import enum

from sqlalchemy import String, BigInteger, ForeignKey, DateTime, Enum, Index, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class WaitlistStatus(str, enum.Enum):
    waiting = "waiting"
    offered = "offered"
    expired = "expired"
    converted = "converted"
    cancelled = "cancelled"


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entries"
    __table_args__ = (
        Index("idx_waitlist_queue", "show_id", "category_id", "status", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    show_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shows.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("seat_categories.id"))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    status: Mapped[WaitlistStatus] = mapped_column(Enum(WaitlistStatus, name="waitlist_status"), default=WaitlistStatus.waiting)
    position: Mapped[int] = mapped_column(BigInteger, autoincrement=True)
    offered_seat_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("show_seats.id"), nullable=True)
    offer_token: Mapped[str] = mapped_column(String(64), nullable=True)
    offer_expires_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

    show = relationship("Show")
    category = relationship("SeatCategory")
    offered_seat = relationship("ShowSeat")
