from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import asin, ceil, cos, radians, sin, sqrt
from typing import Protocol

from app.models.menu import MenuItem, Restaurant
from app.schemas.combos import Location


class ProviderError(Exception):
    """A provider could not supply a usable response."""


class RateLimited(ProviderError):
    def __init__(self, retry_after: int):
        super().__init__("IndiaRestros is temporarily rate limited. Try again shortly.")
        self.retry_after = retry_after


class RestaurantProvider(Protocol):
    async def search_restaurants(self, location: Location, radius_m: int) -> list[Restaurant]: ...
    async def get_menu_items(self, restaurant: Restaurant) -> list[MenuItem]: ...


def retry_seconds(header: str) -> int:
    try:
        return max(1, int(header))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(header)
            return max(1, ceil((retry_at - datetime.now(timezone.utc)).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            return 60


def distance_m(location: Location, latitude: float, longitude: float) -> int:
    origin_lat, target_lat = radians(location.latitude), radians(latitude)
    delta_lat = target_lat - origin_lat
    delta_lon = radians(longitude - location.longitude)
    chord = sin(delta_lat / 2) ** 2 + cos(origin_lat) * cos(target_lat) * sin(delta_lon / 2) ** 2
    return round(2 * 6_371_000 * asin(sqrt(min(1, max(0, chord)))))
