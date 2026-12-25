"""Order request and response schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OrderCreateRequest(BaseModel):
    """Client cannot override user_id, prices, subtotal, total, or status."""

    model_config = ConfigDict(extra="forbid")

    delivery_address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class OrderItemResponse(BaseModel):
    id: int
    dish_id: int | None = None
    dish_external_id: str | None = None
    dish_name_snapshot: str
    unit_price_snapshot: float
    quantity: int
    line_total_snapshot: float


class OrderResponse(BaseModel):
    id: int
    restaurant_id: int | None = None
    restaurant_external_id: str | None = None
    restaurant_name_snapshot: str
    status: str
    delivery_address: str
    subtotal: float
    delivery_fee: float
    total: float
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None
    status_updated_at: datetime
    created_at: datetime
    items: list[OrderItemResponse]
