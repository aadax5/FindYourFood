import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import walking

STOPS = [
    {"latitude": 20.2985, "longitude": 85.8240},
    {"latitude": 20.2940, "longitude": 85.8281},
    {"latitude": 20.3021, "longitude": 85.8238},
]


def test_walking_paths_follow_provider_geometry_and_reuse_cached_results():
    calls = []
    geometry = [[85.8240, 20.2985], [85.826, 20.295], [85.8281, 20.294], [85.8238, 20.3021]]

    def upstream(request):
        calls.append(request)
        assert "/routed-foot/route/v1/driving/" in request.url.path
        assert request.url.params["radiuses"] == "75;75;75"
        return httpx.Response(200, json={
            "code": "Ok", "routes": [{"distance": 1900, "duration": 1300,
                                      "geometry": {"type": "LineString", "coordinates": geometry}}],
        })

    with TestClient(create_app(transport=httpx.MockTransport(upstream))) as client:
        for _ in range(2):
            response = client.post("/api/v1/routes/walking", json={"stops": STOPS})
            assert response.status_code == 200
            assert response.json()["path"][1] == {"latitude": 20.295, "longitude": 85.826}
        assert len(calls) == 1


@pytest.mark.parametrize("stops", [[STOPS[0]], [STOPS[0], STOPS[0]], STOPS * 2])
def test_walking_validation(stops):
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/routes/walking", json={"stops": stops}).status_code == 422


@pytest.mark.parametrize(("code", "payload", "expected"), [
    (400, {"code": "NoSegment"}, 404), (429, {}, 429), (200, {"routes": []}, 503), (503, {}, 503),
])
def test_route_failures_do_not_produce_a_line(code, payload, expected):
    transport = httpx.MockTransport(lambda request: httpx.Response(code, json=payload))
    with TestClient(create_app(transport=transport)) as client:
        result = client.post("/api/v1/routes/walking", json={"stops": STOPS[:2]})
        assert result.status_code == expected
        assert "path" not in result.json()


def test_walking_wall_clock_deadline_returns_service_unavailable(monkeypatch):
    monkeypatch.setattr(walking, "REQUEST_TIMEOUT_SECONDS", 0)

    async def slow_provider(request):
        await asyncio.sleep(10)

    with TestClient(create_app(transport=httpx.MockTransport(slow_provider))) as client:
        result = client.post("/api/v1/routes/walking", json={"stops": STOPS[:2]})
        assert result.status_code == 503


def test_walking_reports_upstream_retry_after():
    transport = httpx.MockTransport(lambda request: httpx.Response(429, headers={"Retry-After": "17"}))
    with TestClient(create_app(transport=transport)) as client:
        result = client.post("/api/v1/routes/walking", json={"stops": STOPS[:2]})
        assert result.status_code == 429
        assert result.headers["Retry-After"] == "17"
