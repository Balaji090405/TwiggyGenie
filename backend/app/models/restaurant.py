"""Restaurant and Dish ORM models."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Restaurant(Base):
    """Restaurant catalog record. Descriptions are untrusted display data only."""

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_restaurants_rating_range"),
        CheckConstraint("average_prep_time >= 0", name="ck_restaurants_prep_non_negative"),
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_restaurants_lat_range"),
        CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="ck_restaurants_lon_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str | None] = mapped_column(
        String(100), unique=True, index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cuisine: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False, index=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    opening_hours: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    average_prep_time: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
    )


class Dish(Base):
    """Menu item record linked to a Restaurant."""

    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_dishes_price_non_negative"),
        CheckConstraint("prep_time >= 0", name="ck_dishes_prep_non_negative"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_dishes_rating_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str | None] = mapped_column(
        String(100), unique=True, index=True, nullable=True
    )
    restaurant_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_veg: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    contains_egg: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_jain_friendly: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    spice_level: Mapped[str] = mapped_column(String(30), default="medium", nullable=False)
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    prep_time: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    availability: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")
