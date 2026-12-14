from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import Settings
from app.core.request_limits import RequestLimits
from app.providers.demo import DemoProvider
from app.providers.indiarestros import IndiaRestros
from app.services.discovery import DiscoveryService
from app.services.walking import WalkingService


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            base_url=settings.provider_url.rstrip("/") + "/",
            headers={"User-Agent": settings.user_agent, "Accept": "application/json"},
            timeout=httpx.Timeout(3.0), transport=transport,
        ) as client:
            app.state.discovery = DiscoveryService(
                IndiaRestros(client, settings.cache_ttl), DemoProvider(), settings.mode, settings.demo_fallback,
            )
            app.state.walking = WalkingService(client, settings.walking_url) if settings.allows_walking_routes else None
            yield

    app = FastAPI(title="BudgetBite", version="0.1.0", lifespan=lifespan)
    app.add_middleware(RequestLimits, settings=settings)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"], allow_headers=["Content-Type"], expose_headers=["Retry-After"],
    )
    app.include_router(router)
    return app


app = create_app()
