import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import request_limits
from app.core.config import Settings
from app.main import create_app


FRONTEND = "https://budgetbite.example"
ORIGIN = {"latitude": 20.2961, "longitude": 85.8245}
STOPS = [ORIGIN, {"latitude": 20.294, "longitude": 85.8281}]
COMBOS = "/api/v1/combos/generate"
NEARBY = "/api/v1/locations/nearby"
WALKING = "/api/v1/routes/walking"
COMBO_REQUEST = {"budget_inr": "150", "location": ORIGIN}


def external_call(request):
    pytest.fail(f"Unexpected call to {request.url.host}")


def create_demo_app(**settings):
    return create_app(Settings(mode="demo", **settings), transport=httpx.MockTransport(external_call))


@pytest.mark.parametrize("requested_mode", [None, "live", "auto", "demo"])
def test_deployment_demo_mode_uses_fixtures_and_never_contacts_providers(requested_mode):
    source = {} if requested_mode is None else {"source_mode": requested_mode}
    other_location = {"latitude": 28.61, "longitude": 77.21}
    with TestClient(create_demo_app(walking_routes_enabled=True, demo_fallback=False)) as client:
        assert client.get("/api/v1/health").json()["source_mode"] == "demo"
        nearby = client.get(NEARBY, params={**other_location, **source})
        combo = client.post(COMBOS, json={**COMBO_REQUEST, "location": other_location, **source})
        for response in (nearby, combo):
            assert response.status_code == 200
            assert response.json()["source_mode"] == "demo"
            assert response.json()["search_location"] == ORIGIN
            assert len(response.json()["restaurants"]) == 6
        assert combo.json()["results"]
        assert combo.json()["walking_routes_enabled"] is False
        assert client.post(WALKING, json={"stops": STOPS}).status_code == 403


def test_walking_can_be_disabled_without_locking_restaurant_sources():
    settings = Settings(mode="auto", walking_routes_enabled=False)
    with TestClient(create_app(settings, transport=httpx.MockTransport(external_call))) as client:
        assert client.get("/api/v1/health").json()["source_mode"] == "auto"
        assert client.post(WALKING, json={"stops": STOPS}).status_code == 403


def test_environment_controls(monkeypatch):
    values = {
        "CORS_ORIGINS": f"{FRONTEND}, https://preview.example",
        "RESTAURANT_SOURCE_MODE": "demo",
        "WALKING_ROUTES_ENABLED": "false",
        "RATE_LIMIT_REQUESTS": "7",
        "RATE_LIMIT_WINDOW_SECONDS": "25",
        "RATE_LIMIT_CLIENT_IP_SOURCE": "render",
        "MAX_REQUEST_BODY_BYTES": "8192",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = Settings.load()
    assert settings.cors_origins == [FRONTEND, "https://preview.example"]
    assert settings.mode == "demo"
    assert not settings.walking_routes_enabled
    assert (settings.rate_limit_requests, settings.rate_limit_window_seconds) == (7, 25)
    assert settings.rate_limit_client_ip_source == "render"
    assert settings.max_request_body_bytes == 8192

    with TestClient(create_app(settings, transport=httpx.MockTransport(external_call))) as client:
        preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
        for origin in (FRONTEND, "https://preview.example"):
            response = client.options(COMBOS, headers={**preflight, "Origin": origin})
            assert response.status_code == 200
            assert response.headers["Access-Control-Allow-Origin"] == origin
            assert "Access-Control-Allow-Credentials" not in response.headers
        rejected = client.post(COMBOS, json=COMBO_REQUEST, headers={"Origin": "https://unlisted.example"})
        assert "Access-Control-Allow-Origin" not in rejected.headers


@pytest.mark.parametrize("invalid_origin", ["*", "null", "https://*.example", "https://demo.example/", "https://user@demo.example"])
def test_cors_rejects_non_origin_configuration(invalid_origin):
    with pytest.raises(ValidationError):
        Settings(cors_origins=[invalid_origin])


def test_rate_limit_shares_budget_across_routes_and_resets(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(request_limits, "monotonic", lambda: clock[0])
    with TestClient(create_demo_app(
        rate_limit_requests=2, rate_limit_window_seconds=15, cors_origins=[FRONTEND],
    )) as client:
        assert client.get(NEARBY, params=ORIGIN, headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 200
        assert client.post(COMBOS, json=COMBO_REQUEST, headers={"CF-Connecting-IP": "192.0.2.2"}).status_code == 200
        limited = client.post(WALKING, json={"stops": STOPS}, headers={"Origin": FRONTEND})
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "15"
        assert limited.headers["access-control-allow-origin"] == FRONTEND
        assert limited.headers["access-control-expose-headers"] == "Retry-After"
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/demo/areas").status_code == 200
        preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
        assert client.options(COMBOS, headers={**preflight, "Origin": FRONTEND}).status_code == 200
        assert client.options(COMBOS, headers={**preflight, "Origin": "https://unlisted.example"}).status_code == 400
        clock[0] += 15
        assert client.post(COMBOS, json=COMBO_REQUEST).status_code == 200


def test_render_uses_only_the_ingress_client_header():
    app = create_demo_app(rate_limit_requests=1, rate_limit_client_ip_source="render")
    with TestClient(app) as client:
        def search(headers):
            return client.get(NEARBY, params=ORIGIN, headers=headers).status_code

        assert search({"CF-Connecting-IP": "2001:db8::1", "X-Forwarded-For": "192.0.2.4"}) == 200
        assert search({"CF-Connecting-IP": "2001:db8:0:0::1", "X-Forwarded-For": "192.0.2.5"}) == 429
        assert search({"CF-Connecting-IP": "192.0.2.9", "X-Forwarded-For": "192.0.2.4"}) == 200
        assert search({"CF-Connecting-IP": "::ffff:192.0.2.9"}) == 429
        assert search({"X-Forwarded-For": "192.0.2.6"}) == 200
        assert search({"CF-Connecting-IP": "192.0.2.7, 192.0.2.8"}) == 429
        assert search([("CF-Connecting-IP", "192.0.2.7"), ("CF-Connecting-IP", "192.0.2.8")]) == 429


def test_active_rate_windows_are_not_evicted_when_storage_is_full(monkeypatch):
    monkeypatch.setattr(request_limits, "MAX_TRACKED_CLIENTS", 2)
    app = create_demo_app(rate_limit_requests=1, rate_limit_client_ip_source="render")
    with TestClient(app) as client:
        statuses = [
            client.get(NEARBY, params=ORIGIN, headers={"CF-Connecting-IP": address}).status_code
            for address in ["192.0.2.1", "192.0.2.2", "192.0.2.3", "192.0.2.1"]
        ]
    assert statuses == [200, 200, 429, 429]


def test_body_limit_accepts_exact_size_and_rejects_larger_content_length():
    body = json.dumps(COMBO_REQUEST).encode()
    with TestClient(create_demo_app(max_request_body_bytes=len(body), cors_origins=[FRONTEND])) as client:
        headers = {"Content-Type": "application/json", "Origin": FRONTEND}
        assert client.post(COMBOS, content=body, headers=headers).status_code == 200
        rejected = client.post(COMBOS, content=body + b" ", headers=headers)
        assert rejected.status_code == 413
        assert rejected.headers["access-control-allow-origin"] == FRONTEND


@pytest.mark.parametrize("declared", [None, b"2"])
def test_body_limit_counts_actual_bytes_across_chunks(declared):
    received = []
    sent = []
    headers = [(b"content-type", b"application/json")]
    if declared is not None:
        headers.append((b"content-length", declared))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "path": COMBOS, "headers": headers,
        "scheme": "http", "query_string": b"", "server": ("test", 80),
    }

    async def receive():
        received.append(True)
        return {"type": "http.request", "body": b" " * 45, "more_body": len(received) == 1}

    async def send(message):
        sent.append(message)

    asyncio.run(create_demo_app(max_request_body_bytes=64)(scope, receive, send))
    assert len(received) == 2
    assert sent[0]["status"] == 413


def test_body_read_deadline_returns_408(monkeypatch):
    monkeypatch.setattr(request_limits, "BODY_READ_TIMEOUT_SECONDS", 0)

    async def slow_body():
        yield b"{"
        await asyncio.sleep(10)
        yield b"}"

    async def send_request():
        transport = httpx.ASGITransport(app=create_demo_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(COMBOS, content=slow_body())

    assert asyncio.run(send_request()).status_code == 408
