import json
from datetime import datetime, timezone
from pathlib import Path

from app.models.menu import MenuItem, Restaurant
from app.providers.base import distance_m
from app.schemas.combos import DemoArea, Location

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "demo" / "bhubaneswar.json"


class DemoProvider:
    def __init__(self):
        data = json.loads(FIXTURES.read_text(encoding="utf-8"))
        self.area = DemoArea.model_validate(data["area"])
        self.restaurants: list[Restaurant] = []
        self.menus: dict[str, list[MenuItem]] = {}
        observed_at = datetime.now(timezone.utc)
        for record in data["restaurants"]:
            fields = {key: value for key, value in record.items() if key != "items"}
            restaurant = Restaurant(provider="demo", city="Bhubaneswar", state="Odisha", **fields)
            self.restaurants.append(restaurant)
            self.menus[restaurant.id] = [
                MenuItem(
                    id=f"{restaurant.id}:{index}", restaurant_id=restaurant.id,
                    category=category, name=name, price_paise=price, is_vegetarian=veg,
                    observed_at=observed_at,
                )
                for index, (category, name, price, veg) in enumerate(record["items"])
            ]

    async def search_restaurants(self, location: Location, radius_m: int) -> list[Restaurant]:
        nearby = []
        for restaurant in self.restaurants:
            if restaurant.latitude is None or restaurant.longitude is None:
                continue
            distance = distance_m(location, restaurant.latitude, restaurant.longitude)
            if distance <= radius_m:
                nearby.append(restaurant.model_copy(update={"distance_m": distance}))
        return sorted(nearby, key=lambda restaurant: (restaurant.distance_m, restaurant.id))

    async def get_menu_items(self, restaurant: Restaurant) -> list[MenuItem]:
        return self.menus.get(restaurant.id, [])
