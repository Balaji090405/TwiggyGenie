"""Cart request and response schemas."""

from pydantic import BaseModel, ConfigDict, Field


class CartItemAddRequest(BaseModel):
    """Client may specify only dish_id (int DB id or external id like 'D0001') and quantity."""

    model_config = ConfigDict(extra="forbid")

    dish_id: int | str
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdateRequest(BaseModel):
    """Setting quantity to 0 removes the item from the cart."""

    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(ge=0, le=50)


class CartItemResponse(BaseModel):
    id: int
    dish_id: int
    dish_external_id: str | None = None
    dish_name: str
    unit_price: float
    quantity: int
    line_total: float
    is_veg: bool
    is_jain_friendly: bool
    allergens: list[str]
    prep_time: int
    availability: bool


class CartResponse(BaseModel):
    id: int | None = None
    restaurant_id: int | None = None
    restaurant_external_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartItemResponse]
    subtotal: float
    delivery_fee: float
    total: float
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None
