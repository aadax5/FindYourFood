import asyncio
import re
from collections import OrderedDict, deque
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from hashlib import sha256
from math import ceil
from time import monotonic
from urllib.parse import urljoin

import httpx
from pydantic import HttpUrl, TypeAdapter, ValidationError

from app.models.menu import Category, MenuItem, Restaurant
from app.providers.base import ProviderError, RateLimited, distance_m
from app.schemas.combos import Location

PAGE_SIZE = 12
MAX_PAGES = 2
ALIASES: dict[Category, tuple[str, ...]] = {
    "dessert": ("dessert", "desserts", "brownie", "ice cream", "kheer", "gulab jamun", "sweets", "rasagola"),
    "drink": ("drink", "drinks", "beverage", "beverages", "tea", "coffee", "lassi", "soft drinks", "shakes"),
    "starter": ("starter", "starters", "appetizers", "paneer tikka"),
    "snack": ("snack", "snacks", "samosa", "pakora", "garlic breads & dips"),
    "main_course": (
        "main", "main course", "mains", "pizza", "biryani", "thali", "burger", "burgers",
        "noodles", "fried rice", "rolls", "rice bowls", "masala dosa", "value meals",
    ),
}
CATEGORIES = {alias: category for category, aliases in ALIASES.items() for alias in aliases}
HTTP_URL = TypeAdapter(HttpUrl)
DATE = TypeAdapter(datetime)


def normalise_category(section: str | None, dish: str | None, name: str) -> Category:
    for source in (dish, section, name):
        label = " ".join((source or "").lower().replace("-", " ").split())
        if label in CATEGORIES:
            return CATEGORIES[label]
        # Match known words within section titles such as "Drinks (Beverages)".
        if source and source == section:
            for alias, category in CATEGORIES.items():
                if re.search(rf"\b{re.escape(alias)}\b", label):
                    return category
    return "other"


def price_paise(raw) -> int | None:
    try:
        amount = Decimal(str(raw))
        if not amount.is_finite() or amount < 0 or amount > 1_000_000_000:
            return None
        numerator, denominator = amount.as_integer_ratio()
        paise, fraction = divmod(numerator * 100, denominator)
        return paise if fraction == 0 else None
    except (InvalidOperation, ValueError):
        return None


def optional_text(value) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def known_bool(value) -> bool | None:
    return value if isinstance(value, bool) else None


def safe_url(value) -> HttpUrl | None:
    if isinstance(value, str) and value.startswith("/r/"):
        value = urljoin("https://indiarestros.com", value)
    try:
        return HTTP_URL.validate_python(value)
    except ValidationError:
        return None


def updated(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return DATE.validate_python(value)
    except ValidationError:
        return None


def retry_seconds(header: str) -> int:
    try:
        return max(1, int(header))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(header)
            return max(1, ceil((retry_at - datetime.now(timezone.utc)).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            return 60


class IndiaRestros:
    def __init__(self, client: httpx.AsyncClient, ttl_seconds: int):
        self.client = client
        self.ttl_seconds = ttl_seconds
        self.cache: OrderedDict[str, tuple[float, dict, datetime]] = OrderedDict()
        self.recent_requests: deque[float] = deque()
        self.cooldown_until = 0.0
        self.connections = asyncio.Semaphore(4)
        self.menu_requests: dict[str, asyncio.Task] = {}

    def reserve_request(self) -> None:
        now = monotonic()
        if self.cooldown_until > now:
            raise RateLimited(ceil(self.cooldown_until - now))
        while self.recent_requests and now - self.recent_requests[0] >= 60:
            self.recent_requests.popleft()
        if len(self.recent_requests) >= 120:
            raise RateLimited(ceil(60 - (now - self.recent_requests[0])))
        self.recent_requests.append(now)

    async def get(
        self, path: str, params: dict | None = None, *, cache: bool = False,
    ) -> tuple[dict, datetime]:
        if cache and path in self.cache:
            expiry, payload, observed_at = self.cache.pop(path)
            if monotonic() < expiry:
                self.cache[path] = (expiry, payload, observed_at)
                return payload, observed_at

        for attempt in range(2):
            try:
                async with self.connections:
                    self.reserve_request()
                    response = await self.client.get(path, params=params)
                if response.status_code == 429:
                    delay = retry_seconds(response.headers.get("Retry-After", "60"))
                    self.cooldown_until = max(self.cooldown_until, monotonic() + delay)
                    raise RateLimited(delay)
                if cache and response.status_code == 404:
                    return {"menu": None}, datetime.now(timezone.utc)
                response.raise_for_status()
                break
            except (httpx.RequestError, httpx.HTTPStatusError) as error:
                retryable = isinstance(error, httpx.RequestError) or error.response.status_code >= 500
                if attempt or not retryable:
                    raise ProviderError("IndiaRestros is temporarily unavailable.") from error
                await asyncio.sleep(0.25)

        try:
            payload = response.json(parse_float=Decimal)
        except ValueError as error:
            raise ProviderError("IndiaRestros returned unreadable data.") from error
        if not isinstance(payload, dict):
            raise ProviderError("IndiaRestros returned an unexpected response.")
        observed_at = datetime.now(timezone.utc)
        if cache:
            cache_control = response.headers.get("Cache-Control", "").lower()
            max_age = re.search(r"(?:^|,)\s*max-age=(\d+)", cache_control)
            ttl = min(self.ttl_seconds, int(max_age[1])) if max_age else self.ttl_seconds
            age = response.headers.get("Age", "0")
            ttl -= int(age) if age.isdecimal() else 0
            if ttl > 0 and not re.search(r"\b(no-store|no-cache|private)\b", cache_control):
                self.cache[path] = (monotonic() + ttl, payload, observed_at)
                if len(self.cache) > 256:
                    self.cache.popitem(last=False)
        return payload, observed_at

    async def search_restaurants(self, location: Location, radius_m: int) -> list[Restaurant]:
        offset = 0
        restaurants = {}
        for _ in range(MAX_PAGES):
            page, _ = await self.get("restaurants", {
                "lat": location.latitude, "lon": location.longitude, "radius_m": radius_m,
                "limit": PAGE_SIZE, "offset": offset,
            })
            records = page.get("results")
            if not isinstance(records, list) or (records and not any(isinstance(row, dict) for row in records)):
                raise ProviderError("IndiaRestros returned an unexpected restaurant list.")
            for record in records:
                if not isinstance(record, dict):
                    continue
                external_id, name = optional_text(record.get("id")), optional_text(record.get("name"))
                if not external_id or not name or not re.fullmatch(r"IRR-[a-zA-Z0-9]+", external_id):
                    continue
                try:
                    point = Location(latitude=record.get("lat"), longitude=record.get("lon"))
                except ValidationError:
                    continue
                distance = distance_m(location, point.latitude, point.longitude)
                if distance > radius_m:
                    continue
                restaurant = Restaurant(
                    id=f"indiarestros:{external_id}", provider="indiarestros", provider_id=external_id,
                    name=name, address=optional_text(record.get("address")),
                    locality=optional_text(record.get("locality")), city=optional_text(record.get("city")),
                    state=optional_text(record.get("state")), latitude=point.latitude, longitude=point.longitude,
                    distance_m=distance, is_open=known_bool(record.get("open_now")),
                    source_url=safe_url(record.get("url")), data_updated_at=updated(record.get("updated")),
                )
                restaurants.setdefault(restaurant.id, restaurant)
            next_offset = page.get("next_offset")
            if not records or type(next_offset) is not int or next_offset <= offset:
                break
            offset = next_offset
        return sorted(restaurants.values(), key=lambda restaurant: (restaurant.distance_m, restaurant.id))

    async def get_menu_items(self, restaurant: Restaurant) -> list[MenuItem]:
        path = f"restaurants/{restaurant.provider_id}/menu"
        task = self.menu_requests.get(path)
        if task is None:
            task = asyncio.create_task(self.get(path, cache=True))
            self.menu_requests[path] = task
            task.add_done_callback(lambda done: self.menu_requests.pop(path, None))
        payload, observed_at = await task
        menu = payload.get("menu", payload)
        if menu is None:
            return []
        sections = menu.get("sections") if isinstance(menu, dict) else None
        if not isinstance(sections, list):
            raise ProviderError("IndiaRestros returned an unexpected menu.")
        items = []
        for section in sections:
            if not isinstance(section, dict) or not isinstance(section.get("items"), list):
                continue
            label = optional_text(section.get("name"))
            for item in section["items"]:
                if not isinstance(item, dict) or not (name := optional_text(item.get("name"))):
                    continue
                price = price_paise(item.get("price"))
                native_id = item.get("id")
                native_id = str(native_id) if type(native_id) in (int, str) else None
                description = optional_text(item.get("desc"))
                identity = native_id or sha256(repr((label, name, description, price)).encode()).hexdigest()[:24]
                items.append(MenuItem(
                    id=f"{restaurant.id}:{identity}", restaurant_id=restaurant.id,
                    provider_item_id=native_id, name=name, section=label, description=description,
                    category=normalise_category(label, optional_text(item.get("dish")), name),
                    price_paise=price, is_vegetarian=known_bool(item.get("veg")),
                    menu_source=optional_text(menu.get("source")),
                    source_url=safe_url(item.get("source_url") or menu.get("source_url")),
                    menu_updated_at=updated(item.get("updated") or menu.get("updated")),
                    observed_at=observed_at,
                ))
        return items
