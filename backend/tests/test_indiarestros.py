from collections import Counter

import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.indiarestros import normalise_category, price_paise


def test_live_pagination_menu_normalisation_and_cache(monkeypatch):
    calls = Counter()
    clock = [100.0]
    monkeypatch.setattr("app.providers.indiarestros.monotonic", lambda: clock[0])

    def upstream(request):
        assert request.headers["User-Agent"] == "BudgetBite/0.1"
        name = request.url.path.rsplit("/", 1)[-1]
        if name == "restaurants":
            offset = int(request.url.params["offset"])
            calls[f"search:{offset}"] += 1
            return httpx.Response(200, json={
                "results": [{
                    "id": "IRR-ABCDEFGHIJ" if offset == 0 else "IRR-0123456789",
                    "name": "Provider listing", "lat": 20.2961, "lon": 85.8245, "open_now": None,
                    "url": "https://indiarestros.com/r/provider-listing",
                }],
                "next_offset": 12 if offset == 0 else None,
            })
        if "IRR-0123456789" in request.url.path:
            calls["no_menu"] += 1
            return httpx.Response(200, json={"menu": None})
        calls["menu"] += 1
        return httpx.Response(200, headers={"Cache-Control": "public, max-age=10"}, json={
            "source": "example", "updated": "2026-10-10", "source_url": "https://example.com/menu",
            "sections": [
                {"name": "Main Course", "items": [{"name": "Meal", "price": 49.95, "veg": True}]},
                {"name": "Desserts", "items": [{"name": "Mystery sweet", "price": None}]},
                {"name": "Drinks (Beverages)", "items": [{"name": "Lime water", "price": 12.05}]},
            ],
        })

    body = {
        "budget_inr": "62", "location": {"latitude": 20.2961, "longitude": 85.8245},
        "categories": ["main_course", "drink"], "source_mode": "live",
    }
    with TestClient(create_app(Settings(), httpx.MockTransport(upstream))) as client:
        result = client.post("/api/v1/combos/generate", json=body).json()["results"][0]
        assert result["total_paise"] == 6200 and result["remaining_paise"] == 0
        assert result["items"][0]["menu_updated_at"].startswith("2026-10-10")
        assert result["items"][1]["is_vegetarian"] is None
        assert result["restaurants"][0]["is_open"] is None
        assert result["restaurants"][0]["source_url"].endswith("provider-listing")
        assert result["items"][0]["source_url"] == "https://example.com/menu"
        client.post("/api/v1/combos/generate", json=body)
        assert calls == {"search:0": 2, "search:12": 2, "menu": 1, "no_menu": 1}
        clock[0] += 11
        client.post("/api/v1/combos/generate", json=body)
        assert calls["menu"] == 2


def test_normalisation_uses_known_categories_and_exact_paise():
    assert normalise_category("Today's specials", "gulab-jamun", "Sweet") == "dessert"
    assert normalise_category("Seasonal selections", None, "Special") == "other"
    assert price_paise("45.50") == 4550
    for invalid in (None, "NaN", "Infinity", "free-ish", "-0.01", "1.001", False):
        assert price_paise(invalid) is None
