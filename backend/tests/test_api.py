import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ORIGIN = {"latitude": 20.2961, "longitude": 85.8245}
DEFAULT = ["main_course", "dessert", "drink"]


def forbidden(request):
    pytest.fail(f"Demo unexpectedly contacted {request.url.host}")


@pytest.fixture
def demo():
    with TestClient(create_app(transport=httpx.MockTransport(forbidden))) as client:
        yield client


def request_combos(client, **overrides):
    return client.post("/api/v1/combos/generate", json={
        "budget_inr": "150", "location": ORIGIN, "source_mode": "demo", **overrides,
    })


def test_demo_endpoints(demo):
    assert demo.get("/api/v1/health").json() == {"status": "ok", "source_mode": "auto"}
    assert demo.get("/api/v1/demo/status").json() == {"available": True, "restaurant_count": 6}
    assert demo.get("/api/v1/demo/areas").json()[0]["id"] == "bhubaneswar"
    nearby = demo.get("/api/v1/locations/nearby", params={**ORIGIN, "radius_m": 350, "source_mode": "demo"})
    assert nearby.status_code == 200
    assert len(nearby.json()["restaurants"]) == 1


def test_demo_combos_and_rankings(demo):
    response = request_combos(demo, dietary_preference="vegetarian").json()
    combos = response["results"]
    assert response["source_mode"] == "demo"
    assert len(response["restaurants"]) == 6
    assert any(r["id"] == "demo-empty" for r in response["restaurants"])
    assert "demo-empty" not in response["lowest_prices_paise"]
    assert response["lowest_prices_paise"]["demo-rice-counter"] == 1800
    assert {combo["restaurant_count"] for combo in combos} == {1, 2}
    assert len({combo["id"] for combo in combos}) == len(combos)
    for combo in combos:
        assert [item["category"] for item in combo["items"]] == DEFAULT
        assert all(item["is_vegetarian"] is True for item in combo["items"])
        assert combo["is_complete"]
        assert sum(item["price_paise"] for item in combo["items"]) == combo["total_paise"] <= 15000
        assert combo["remaining_paise"] + combo["total_paise"] == 15000
        assert set(combo["restaurant_ids"]) == {item["restaurant_id"] for item in combo["items"]}
    indexed = {combo["id"]: combo for combo in combos}
    for ids in response["orderings"].values():
        assert set(ids) == indexed.keys()
    cheapest = [indexed[id_]["total_paise"] for id_ in response["orderings"]["cheapest"]]
    assert cheapest == sorted(cheapest)
    closest = [
        max(restaurant["distance_m"] for restaurant in indexed[id_]["restaurants"])
        for id_ in response["orderings"]["closest"]
    ]
    assert closest == sorted(closest)
    assert response == request_combos(demo, dietary_preference="vegetarian").json()


def test_precision_and_stop_enforcement(demo):
    options = {"categories": ["drink", "main_course", "dessert"], "max_restaurants": 1}
    results = request_combos(demo, budget_inr="124.00", **options).json()["results"]
    assert results and all(combo["total_paise"] == 12400 for combo in results)
    assert all(combo["restaurant_count"] == 1 for combo in results)
    assert [item["category"] for item in results[0]["items"]] == options["categories"]
    assert not request_combos(demo, budget_inr="123.99", **options).json()["results"]
    assert request_combos(demo, budget_inr="0.01").status_code == 200


def test_no_unknown_prices_and_partial_is_opt_in(demo):
    snacks = request_combos(demo, categories=["snack"]).json()["results"]
    assert all(item["name"] != "Seasonal pastry" for combo in snacks for item in combo["items"])
    assert any(item["is_vegetarian"] is None for combo in snacks for item in combo["items"])
    partial_options = {"budget_inr": "45", "categories": ["dessert", "drink", "main_course"]}
    empty = request_combos(demo, **partial_options).json()
    assert not empty["results"] and not empty["partial_results"]
    partial = request_combos(demo, allow_partial=True, **partial_options).json()
    assert not partial["results"]
    assert any(combo["missing_categories"] == ["main_course"] for combo in partial["partial_results"])
    assert all(not combo["is_complete"] for combo in partial["partial_results"])


def test_non_vegetarian_selection_and_category_removal(demo):
    results = request_combos(
        demo, categories=["dessert", "main_course"], dietary_preference="non_vegetarian",
    ).json()["results"]
    assert results
    assert all(len(combo["items"]) == 2 for combo in results)
    assert all(item["is_vegetarian"] is False for combo in results for item in combo["items"])


@pytest.mark.parametrize("invalid", [
    {"budget_inr": 0}, {"budget_inr": -1}, {"budget_inr": "1.001"},
    {"location": {"latitude": 91, "longitude": 1}}, {"categories": ["soup"]},
    {"categories": ["drink", "drink"]}, {"radius_m": 20_001}, {"max_restaurants": 4},
])
def test_validation(demo, invalid):
    assert request_combos(demo, **invalid).status_code == 422


@pytest.mark.parametrize("problem", ["timeout", "network", "server", "unexpected", "empty", "rate_limit"])
def test_auto_fallback_and_live_never_inserts_samples(problem):
    calls = []

    def upstream(request):
        calls.append(request)
        if problem == "timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        if problem == "network":
            raise httpx.ConnectError("offline", request=request)
        if problem == "server":
            return httpx.Response(502)
        if problem == "unexpected":
            return httpx.Response(200, json={"restaurants": []})
        if problem == "rate_limit":
            return httpx.Response(429, headers={"Retry-After": "60"})
        return httpx.Response(200, json={"results": []})

    with TestClient(create_app(Settings(), httpx.MockTransport(upstream))) as client:
        remote_origin = {"latitude": 12.9, "longitude": 77.6}
        response = request_combos(client, source_mode="auto", location=remote_origin).json()
        assert response["source_mode"] == "demo"
        assert response["search_location"] == ORIGIN
        assert "Showing demo data" in response["notice"]
        assert all(combo["source_mode"] == "demo" for combo in response["results"])
        live = request_combos(client, source_mode="live")
        if problem == "empty":
            assert live.json()["source_mode"] == "live"
            assert not live.json()["results"]
        else:
            assert live.status_code == 503
        if problem == "rate_limit":
            assert live.headers["Retry-After"] == "60"
            assert len(calls) == 1
