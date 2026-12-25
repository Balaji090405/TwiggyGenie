"""Distance-based delivery ETA calculation service.

Formula:
    ETA (minutes) = prep_time_minutes + travel_time_minutes
    straight_line_km = haversine(origin_lat, origin_lon, rest_lat, rest_lon)
    road_distance_km = straight_line_km * URBAN_ROAD_FACTOR (1.30)
    travel_time_minutes = ceil((road_distance_km / AVG_DELIVERY_SPEED_KMH) * 60)
                          + PICKUP_BUFFER_MINUTES

Constants:
    EARTH_RADIUS_KM = 6371.0
    URBAN_ROAD_FACTOR = 1.30      # Accounts for urban road network vs straight-line distance
    AVG_DELIVERY_SPEED_KMH = 25.0 # Average urban two-wheeler courier speed
    PICKUP_BUFFER_MINUTES = 5     # Order pickup and handoff buffer
"""

from dataclasses import dataclass
import math

EARTH_RADIUS_KM = 6371.0
URBAN_ROAD_FACTOR = 1.30
AVG_DELIVERY_SPEED_KMH = 25.0
PICKUP_BUFFER_MINUTES = 5

# Reference city-center coordinates used only when explicit lat/lon are omitted.
CITY_COORDINATES: dict[str, tuple[float, float]] = {
    "chennai": (13.0827, 80.2707),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "kolkata": (22.5726, 88.3639),
    "ahmedabad": (23.0225, 72.5714),
    "jaipur": (26.9124, 75.7873),
    "kochi": (9.9312, 76.2673),
    "coimbatore": (11.0168, 76.9558),
}


@dataclass(frozen=True)
class ETAResult:
    prep_time_minutes: int
    distance_km: float | None
    travel_time_minutes: int | None
    eta_minutes: int | None
    eta_source: str


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers between two GPS coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def calculate_travel_time(distance_km: float) -> int:
    """Convert estimated road distance (km) to courier travel minutes."""
    riding_minutes = math.ceil((distance_km / AVG_DELIVERY_SPEED_KMH) * 60.0)
    return max(PICKUP_BUFFER_MINUTES, riding_minutes + PICKUP_BUFFER_MINUTES)


def resolve_origin_coordinates(
    *,
    request_lat: float | None = None,
    request_lon: float | None = None,
    profile_lat: float | None = None,
    profile_lon: float | None = None,
    city: str | None = None,
    fallback_city: str | None = None,
) -> tuple[float | None, float | None, str]:
    """Resolve delivery origin coordinates with explicit priority order."""
    if request_lat is not None and request_lon is not None:
        return request_lat, request_lon, "request_coordinates"
    if profile_lat is not None and profile_lon is not None:
        return profile_lat, profile_lon, "profile_coordinates"

    for candidate in (city, fallback_city):
        if candidate:
            coords = CITY_COORDINATES.get(candidate.strip().lower())
            if coords is not None:
                return coords[0], coords[1], "city_center_reference"

    return None, None, "unavailable"


def calculate_eta(
    *,
    prep_time_minutes: int,
    restaurant_lat: float,
    restaurant_lon: float,
    request_lat: float | None = None,
    request_lon: float | None = None,
    profile_lat: float | None = None,
    profile_lon: float | None = None,
    city: str | None = None,
    restaurant_city: str | None = None,
) -> ETAResult:
    """Compute delivery ETA = dish/restaurant prep time + distance-based travel time."""
    safe_prep = max(0, int(prep_time_minutes))
    origin_lat, origin_lon, source = resolve_origin_coordinates(
        request_lat=request_lat,
        request_lon=request_lon,
        profile_lat=profile_lat,
        profile_lon=profile_lon,
        city=city,
        fallback_city=restaurant_city,
    )
    if origin_lat is None or origin_lon is None:
        return ETAResult(
            prep_time_minutes=safe_prep,
            distance_km=None,
            travel_time_minutes=None,
            eta_minutes=None,
            eta_source="unavailable",
        )

    straight_km = haversine_km(origin_lat, origin_lon, restaurant_lat, restaurant_lon)
    road_km = round(straight_km * URBAN_ROAD_FACTOR, 2)
    travel_minutes = calculate_travel_time(road_km)
    return ETAResult(
        prep_time_minutes=safe_prep,
        distance_km=road_km,
        travel_time_minutes=travel_minutes,
        eta_minutes=safe_prep + travel_minutes,
        eta_source=source,
    )
