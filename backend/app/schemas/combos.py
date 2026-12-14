from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.menu import Category, DataSource, MenuItem, Restaurant

SourceMode = Literal["auto", "live", "demo"]
Diet = Literal["any", "vegetarian", "non_vegetarian"]
Ranking = Literal["best_balanced", "cheapest", "fewest_stops", "closest"]
DEFAULT_CATEGORIES: tuple[Category, ...] = ("main_course", "dessert", "drink")
CATEGORY_LABELS: dict[Category, str] = {
    "main_course": "Main course", "dessert": "Dessert", "drink": "Drink",
    "snack": "Snack", "starter": "Starter", "other": "Other",
}
MIN_RADIUS_M = 100
MAX_RADIUS_M = 20_000


class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class DemoArea(Location):
    id: str
    name: str


class NearbyQuery(Location):
    radius_m: int = Field(default=2000, ge=MIN_RADIUS_M, le=MAX_RADIUS_M)
    source_mode: SourceMode | None = None


class ComboRequest(BaseModel):
    budget_inr: Decimal = Field(gt=0, decimal_places=2, allow_inf_nan=False)
    location: Location
    radius_m: int = Field(default=2000, ge=MIN_RADIUS_M, le=MAX_RADIUS_M)
    categories: list[Category] = Field(
        default_factory=lambda: list(DEFAULT_CATEGORIES), min_length=1, max_length=6,
    )
    dietary_preference: Diet = "any"
    max_restaurants: int = Field(default=2, ge=1, le=3)
    source_mode: SourceMode | None = None
    allow_partial: bool = False
    limit: int = Field(default=10, ge=1, le=30)

    @field_validator("categories")
    @classmethod
    def unique_categories(cls, categories: list[Category]) -> list[Category]:
        if len(set(categories)) != len(categories):
            raise ValueError("Each category can be selected once.")
        return categories

    @property
    def budget_paise(self) -> int:
        numerator, denominator = self.budget_inr.as_integer_ratio()
        return numerator * 100 // denominator


class ComboItem(MenuItem):
    price_paise: int = Field(ge=0)


class Combo(BaseModel):
    id: str
    budget_paise: int
    total_paise: int
    remaining_paise: int
    restaurant_count: int
    restaurant_ids: list[str]
    restaurants: list[Restaurant]
    items: list[ComboItem]
    source_mode: DataSource
    ranking_type: Ranking
    ranking_reasons: list[str]
    is_complete: bool
    missing_categories: list[Category]


class NearbyResponse(BaseModel):
    source_mode: DataSource
    notice: str | None = None
    search_location: Location
    restaurants: list[Restaurant]


class ComboResponse(BaseModel):
    source_mode: DataSource
    notice: str | None = None
    search_location: Location
    restaurants: list[Restaurant]
    lowest_prices_paise: dict[str, int]
    demo_area: DemoArea | None = None
    budget_paise: int
    results: list[Combo]
    partial_results: list[Combo]
    orderings: dict[Ranking, list[str]]
    partial_orderings: dict[Ranking, list[str]]
    empty_reason: str | None = None
    walking_routes_enabled: bool = True
