from bisect import insort
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations

from app.models.menu import Category, DataSource, MenuItem, Restaurant
from app.schemas.combos import CATEGORY_LABELS, Combo, ComboItem, ComboRequest, Ranking

RANKINGS: tuple[Ranking, ...] = ("best_balanced", "cheapest", "fewest_stops", "closest")
UNKNOWN_DISTANCE = 40_000_000


@dataclass(frozen=True)
class Candidate:
    items: tuple[ComboItem, ...]
    restaurant_ids: frozenset[str]
    total: int

    @property
    def item_ids(self) -> tuple[str, ...]:
        return tuple(item.id for item in self.items)


def ranking_key(candidate: Candidate, ranking: Ranking, distances: dict[str, int]) -> tuple:
    stops = len(candidate.restaurant_ids)
    proximity = [distances[restaurant_id] for restaurant_id in candidate.restaurant_ids]
    farthest, combined = max(proximity), sum(proximity)
    keys = {
        "best_balanced": (stops, combined, candidate.total),
        "cheapest": (candidate.total, stops, farthest),
        "fewest_stops": (stops, farthest, candidate.total),
        "closest": (farthest, stops, candidate.total),
    }
    return (*keys[ranking], candidate.item_ids)


def search(
    groups: list[list[ComboItem]], budget: int, max_stops: int,
) -> Iterator[Candidate]:
    min_remaining = [0] * (len(groups) + 1)
    for index in reversed(range(len(groups))):
        min_remaining[index] = min_remaining[index + 1] + min(
            item.price_paise for item in groups[index]
        )

    def visit(picked: tuple[ComboItem, ...], restaurants: frozenset[str], total: int):
        depth = len(picked)
        if total + min_remaining[depth] > budget:
            return
        if depth == len(groups):
            yield Candidate(picked, restaurants, total)
            return
        for item in groups[depth]:
            next_restaurants = restaurants | {item.restaurant_id}
            if len(next_restaurants) <= max_stops:
                yield from visit(picked + (item,), next_restaurants, total + item.price_paise)

    yield from visit((), frozenset(), 0)


def select_results(
    candidates: Iterator[Candidate], limit: int, distances: dict[str, int],
) -> tuple[list[Candidate], dict[Ranking, list[Candidate]]]:
    leaders: dict[Ranking, list[tuple[tuple, Candidate]]] = {rank: [] for rank in RANKINGS}
    for candidate in candidates:
        for rank, entries in leaders.items():
            key = ranking_key(candidate, rank, distances)
            if len(entries) < limit or key < entries[-1][0]:
                insort(entries, (key, candidate), key=lambda entry: entry[0])
                if len(entries) > limit:
                    entries.pop()

    # Give each sort a chance to contribute its best candidates to the same result set.
    selected: dict[tuple[str, ...], Candidate] = {}
    for depth in range(limit):
        for entries in leaders.values():
            if len(selected) < limit and depth < len(entries):
                candidate = entries[depth][1]
                selected[candidate.item_ids] = candidate

    orders = {
        rank: sorted(selected.values(), key=lambda candidate: ranking_key(candidate, rank, distances))
        for rank in RANKINGS
    }
    return orders["best_balanced"], orders


def make_response(
    candidates: Iterator[Candidate], request: ComboRequest, source: DataSource,
    restaurants: dict[str, Restaurant], distances: dict[str, int],
) -> tuple[list[Combo], dict[Ranking, list[str]]]:
    selected, orders = select_results(candidates, request.limit, distances)
    ids = {
        candidate.item_ids: sha256(repr(candidate.item_ids).encode()).hexdigest()[:24]
        for candidate in selected
    }
    combos = []
    for candidate in selected:
        categories = {item.category for item in candidate.items}
        missing = [category for category in request.categories if category not in categories]
        restaurant_ids = list(dict.fromkeys(item.restaurant_id for item in candidate.items))
        count = len(restaurant_ids)
        combos.append(Combo(
            id=ids[candidate.item_ids], budget_paise=request.budget_paise,
            total_paise=candidate.total, remaining_paise=request.budget_paise - candidate.total,
            restaurant_count=count, restaurant_ids=restaurant_ids,
            restaurants=[restaurants[restaurant_id] for restaurant_id in restaurant_ids],
            items=list(candidate.items), source_mode=source, ranking_type="best_balanced",
            ranking_reasons=[
                "Contains all selected categories" if not missing else "Contains some selected categories",
                f"{count} restaurant {'stop' if count == 1 else 'stops'} within your limit",
                "Item subtotal is within budget",
            ],
            is_complete=not missing, missing_categories=missing,
        ))
    return combos, {
        rank: [ids[candidate.item_ids] for candidate in ordered]
        for rank, ordered in orders.items()
    }


def generate(
    request: ComboRequest, source: DataSource, restaurants: list[Restaurant], items: list[MenuItem],
) -> tuple[list[Combo], list[Combo], dict[Ranking, list[str]], dict[Ranking, list[str]], str | None]:
    by_id = {restaurant.id: restaurant for restaurant in restaurants}
    distances = {
        restaurant.id: restaurant.distance_m if restaurant.distance_m is not None else UNKNOWN_DISTANCE
        for restaurant in restaurants
    }
    eligible: dict[Category, dict[str, ComboItem]] = {
        category: {} for category in request.categories
    }
    vegetarian = request.dietary_preference == "vegetarian"
    for item in items:
        if item.category not in eligible or item.restaurant_id not in by_id or item.price_paise is None:
            continue
        if request.dietary_preference != "any" and item.is_vegetarian is not vegetarian:
            continue
        eligible[item.category].setdefault(item.id, ComboItem.model_validate(item.model_dump()))

    # Keep the worst case manageable even when the user selects every category.
    cap = min(24, int(200_000 ** (1 / len(request.categories))))
    groups = {}
    missing = []
    for category, candidates in eligible.items():
        if not candidates:
            missing.append(CATEGORY_LABELS[category])
        affordable = [item for item in candidates.values() if item.price_paise <= request.budget_paise]
        cheapest = sorted(affordable, key=lambda item: (item.price_paise, distances[item.restaurant_id], item.id))
        nearest = sorted(affordable, key=lambda item: (distances[item.restaurant_id], item.price_paise, item.id))
        bounded: dict[str, ComboItem] = {}
        for pair in zip(cheapest, nearest):
            for item in pair:
                bounded.setdefault(item.id, item)
            if len(bounded) >= cap:
                break
        groups[category] = list(bounded.values())[:cap]

    available = [group for group in groups.values() if group]
    budget = request.budget_paise
    if len(available) == len(groups):
        results, orders = make_response(
            search(available, budget, request.max_restaurants), request, source, by_id, distances,
        )
        if results:
            return results, [], orders, {}, None

    if missing:
        reason = f"No usable menu items for {', '.join(missing)} at this radius and dietary preference."
    elif len(available) < len(groups) or sum(min(i.price_paise for i in g) for g in available) > budget:
        reason = "The cheapest items for all selected categories exceed your budget."
    else:
        reason = "No available combo fits your budget and restaurant stop limit together."

    if request.allow_partial:
        for size in range(min(len(available), len(groups) - 1), 0, -1):
            candidates = (
                candidate
                for subset in combinations(available, size)
                for candidate in search(list(subset), budget, request.max_restaurants)
            )
            partial, orders = make_response(candidates, request, source, by_id, distances)
            if partial:
                return [], partial, {}, orders, reason
    return [], [], {}, {}, reason
