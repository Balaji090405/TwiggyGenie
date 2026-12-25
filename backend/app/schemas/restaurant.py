"""Restaurant, menu, and delivery ETA schemas."""

from pydantic import BaseModel, ConfigDict


class ETAResponse(BaseModel):
    prep_time_minutes: int
    distance_km: float | None = None
    travel_time_minutes: int | None = None
    eta_minutes: int | None = None
    eta_source: str


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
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


class RestaurantResponse(BaseModel):
    id: int
    external_id: str | None = None
    name: str
    description: str
    cuisine: str
    city: str
    latitude: float
    longitude: float
    rating: float
    is_open: bool
    opening_hours: str
    average_prep_time: int
    eta: ETAResponse
    min_dish_price: float | None = None
    matching_dishes_count: int | None = None


class RestaurantListResponse(BaseModel):
    items: list[RestaurantResponse]
    total: int
    limit: int
    offset: int


class RestaurantMenuResponse(BaseModel):
    restaurant: RestaurantResponse
    items: list[DishResponse]
    total: int
