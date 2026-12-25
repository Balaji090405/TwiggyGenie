"""SQLAlchemy ORM models for multi-participant Group Ordering."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GroupOrder(Base):
    """Collaborative group cart backed by a secure share token and owner-only confirmation."""

    __tablename__ = "group_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'PREVIEWED', 'PLACED', 'CANCELLED')",
            name="ck_group_orders_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_token: Mapped[str] = mapped_column(
        String(96), unique=True, nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(160), default="Group Order", nullable=False)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    restaurant_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("restaurants.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), default="OPEN", nullable=False)
    order_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True
    )
    confirmation_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    confirmation_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    confirmation_total: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    confirmation_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    owner: Mapped["User"] = relationship()  # type: ignore[name-defined]  # noqa: F821
    restaurant: Mapped["Restaurant | None"] = relationship()  # type: ignore[name-defined]  # noqa: F821
    participants: Mapped[list["GroupOrderParticipant"]] = relationship(
        back_populates="group_order",
        cascade="all, delete-orphan",
        order_by="GroupOrderParticipant.id",
    )
    items: Mapped[list["GroupOrderItem"]] = relationship(
        back_populates="group_order",
        cascade="all, delete-orphan",
        order_by="GroupOrderItem.id",
    )


class GroupOrderParticipant(Base):
    """Authenticated user participating in a group order with their own dietary policy."""

    __tablename__ = "group_order_participants"
    __table_args__ = (
        UniqueConstraint("group_order_id", "user_id", name="uq_group_participant_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    diet: Mapped[str] = mapped_column(String(20), nullable=False)
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    group_order: Mapped[GroupOrder] = relationship(back_populates="participants")
    items: Mapped[list["GroupOrderItem"]] = relationship(back_populates="participant")


class GroupOrderItem(Base):
    """Dish added by a specific participant inside a group order."""

    __tablename__ = "group_order_items"
    __table_args__ = (
        UniqueConstraint(
            "group_order_id",
            "participant_id",
            "dish_id",
            name="uq_group_item_participant_dish",
        ),
        CheckConstraint("quantity >= 1", name="ck_group_item_qty_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    participant_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("group_order_participants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dish_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    group_order: Mapped[GroupOrder] = relationship(back_populates="items")
    participant: Mapped[GroupOrderParticipant] = relationship(back_populates="items")
    dish: Mapped["Dish"] = relationship()  # type: ignore[name-defined]  # noqa: F821
