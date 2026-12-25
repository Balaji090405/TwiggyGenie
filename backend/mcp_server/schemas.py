"""Typed Pydantic v2 input and output schemas for all eight Twiggy MCP tools."""

from pydantic import BaseModel, ConfigDict, Field


# --- Shared DTOs ---


class ETAOutput(BaseModel):
    prep_time_minutes: int
    distance_km: float | None = None
    travel_time_minutes: int | None = None
    eta_minutes: int | None = None
    eta_source: str


class DishOutput(BaseModel):
    dish_id: int
    external_id: str | None = None
    restaurant_id: int
    name: str
    description: str
    price: float
    is_veg: bool
    contains_egg: bool
    is_jain_friendly: bool
    spice_level: str
    allergens: list[str]
    prep_time: int
    rating: float
    availability: bool


class MatchingDishSummary(BaseModel):
    dish_id: int
    external_id: str | None = None
    name: str
    price: float
    is_veg: bool
    is_jain_friendly: bool
    allergens: list[str]
    prep_time: int
    rating: float


class RestaurantSummaryOutput(BaseModel):
    restaurant_id: int
    external_id: str | None = None
    name: str
    description: str
    cuisine: str
    city: str
    rating: float
    is_open: bool
    delivery_eta: ETAOutput
    min_dish_price: float | None = None
    matching_dishes_count: int | None = None
    matching_dishes: list[MatchingDishSummary] = Field(default_factory=list)


# --- Tool 1: search_restaurants ---


class SearchRestaurantsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(min_length=1, max_length=120)
    cuisine: str | None = Field(default=None, max_length=120)
    is_veg: bool | None = None
    is_jain_friendly: bool | None = None
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_price: float | None = Field(default=None, ge=0)
    max_eta: int | None = Field(default=None, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class SearchRestaurantsOutput(BaseModel):
    restaurants: list[RestaurantSummaryOutput]
    total: int


# --- Tool 2: get_menu ---


class GetMenuInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restaurant_id: int = Field(gt=0)


class GetMenuOutput(BaseModel):
    restaurant_id: int
    external_id: str | None = None
    restaurant_name: str
    cuisine: str
    city: str
    rating: float
    is_open: bool
    delivery_eta: ETAOutput
    dishes: list[DishOutput]
    total: int


# --- Tool 3: add_to_cart ---


class AddToCartInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=50)


# --- Tool 4: view_cart ---


class CartItemOutput(BaseModel):
    item_id: int
    dish_id: int
    dish_name: str
    quantity: int
    unit_price: float
    line_total: float
    is_veg: bool
    is_jain_friendly: bool
    allergens: list[str]
    prep_time: int
    availability: bool


class CartOutput(BaseModel):
    restaurant_id: int | None = None
    restaurant_name: str | None = None
    items: list[CartItemOutput]
    subtotal: float
    delivery_fee: float
    total: float
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None


# --- Tool 5: preview_order ---


class PreviewOrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_instructions: str | None = Field(default=None, max_length=500)


class PreviewOrderOutput(BaseModel):
    confirmation_id: str
    expires_at: str
    restaurant_id: int
    restaurant_name: str
    items: list[CartItemOutput]
    subtotal: float
    delivery_fee: float
    total: float
    delivery_eta_minutes: int | None = None
    distance_km: float | None = None
    delivery_instructions: str
    confirmation_required: bool = True
    high_value_confirmation_required: bool = False


# --- Tool 6: place_order ---


class PlaceOrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=1, max_length=256)


# --- Tool 7 & 8: track_order / cancel_order ---


class OrderIdInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: int = Field(gt=0)


class OrderItemOutput(BaseModel):
    dish_id: int | None = None
    dish_name: str
    quantity: int
    unit_price: float
    line_total: float


class OrderOutput(BaseModel):
    order_id: int
    status: str
    restaurant_id: int | None = None
    restaurant_name: str
    delivery_address: str
    items: list[OrderItemOutput]
    subtotal: float
    delivery_fee: float
    total: float
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None
    status_updated_at: str
    created_at: str
