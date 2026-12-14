from datetime import datetime
from typing import Literal

from pydantic import BaseModel, HttpUrl, NonNegativeInt

Category = Literal["main_course", "dessert", "drink", "snack", "starter", "other"]
DataSource = Literal["live", "demo"]


class Restaurant(BaseModel):
    id: str
    provider: str
    provider_id: str | None = None
    name: str
    address: str | None = None
    locality: str | None = None
    city: str | None = None
    state: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    distance_m: NonNegativeInt | None = None
    is_open: bool | None = None
    source_url: HttpUrl | None = None
    data_updated_at: datetime | None = None


class MenuItem(BaseModel):
    id: str
    restaurant_id: str
    provider_item_id: str | None = None
    name: str
    description: str | None = None
    section: str | None = None
    category: Category
    price_paise: NonNegativeInt | None = None
    is_vegetarian: bool | None = None
    source_url: HttpUrl | None = None
    menu_source: str | None = None
    menu_updated_at: datetime | None = None
    observed_at: datetime
