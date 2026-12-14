import asyncio
from dataclasses import dataclass

from app.models.menu import DataSource, MenuItem, Restaurant
from app.providers.base import ProviderError, RestaurantProvider
from app.providers.demo import DemoProvider
from app.schemas.combos import ComboRequest, DemoArea, Location, SourceMode

DEMO_NOTICE = "Showing demo data. Restaurants and prices are samples from the Bhubaneswar preset."
LIVE_NOTICE = "Restaurant data: IndiaRestros. Listed prices and availability can change."
MENU_FETCH_LIMIT = 12


@dataclass
class Discovery:
    source: DataSource
    notice: str
    location: Location
    restaurants: list[Restaurant]
    items: list[MenuItem]
    demo_area: DemoArea | None = None


class DiscoveryService:
    def __init__(
        self, live: RestaurantProvider, demo: DemoProvider, mode: SourceMode, demo_fallback: bool,
    ):
        self.live = live
        self.demo = demo
        self.mode = mode
        self.demo_fallback = demo_fallback

    async def load(self, source: DataSource, location: Location, radius_m: int, menus: bool) -> Discovery:
        area = self.demo.area if source == "demo" else None
        if area:
            location = Location(latitude=area.latitude, longitude=area.longitude)
        provider = self.demo if source == "demo" else self.live
        restaurants = await provider.search_restaurants(location, radius_m)
        notice = DEMO_NOTICE if source == "demo" else LIVE_NOTICE
        if not menus:
            return Discovery(source, notice, location, restaurants, [], area)

        menu_results = await asyncio.gather(
            *(provider.get_menu_items(restaurant) for restaurant in restaurants[:MENU_FETCH_LIMIT]),
            return_exceptions=True,
        )
        items = []
        first_error = None
        for menu in menu_results:
            if isinstance(menu, ProviderError):
                first_error = first_error or menu
            elif isinstance(menu, BaseException):
                raise menu
            else:
                items.extend(menu)
        if first_error and not items:
            raise first_error
        if first_error:
            notice += " Some nearby menus could not be loaded."
        return Discovery(source, notice, location, restaurants, items, area)

    async def discover(
        self, location: Location, radius_m: int, mode: SourceMode | None, request: ComboRequest | None = None,
    ) -> Discovery:
        mode = "demo" if self.mode == "demo" else mode or self.mode
        menus = request is not None
        if mode == "demo":
            return await self.load("demo", location, radius_m, menus)

        can_fallback = mode == "auto" and self.demo_fallback
        try:
            data = await self.load("live", location, radius_m, menus)
        except ProviderError as error:
            if not can_fallback:
                raise
            fallback_reason = str(error)
        else:
            available = {item.category for item in data.items if item.price_paise is not None}
            insufficient = not data.restaurants or (request is not None and not set(request.categories) <= available)
            if not insufficient or not can_fallback:
                if insufficient:
                    data.notice += " Live menu coverage is limited in this area."
                return data
            fallback_reason = "Live coverage did not include priced items for all selected categories." if menus else (
                "IndiaRestros returned no nearby listings."
            )

        demo_data = await self.load("demo", location, radius_m, menus)
        demo_data.notice = f"{demo_data.notice} {fallback_reason}"
        return demo_data
