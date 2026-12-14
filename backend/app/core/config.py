import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

from app.schemas.combos import SourceMode


class Settings(BaseModel):
    mode: SourceMode = "auto"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    provider_url: str = "https://indiarestros.com/api/v1"
    user_agent: str = "BudgetBite/0.1"
    cache_ttl: int = Field(default=3600, ge=0)
    demo_fallback: bool = True
    walking_url: str = "https://routing.openstreetmap.de/routed-foot"
    walking_routes_enabled: bool = True
    rate_limit_requests: int = Field(default=12, gt=0)
    rate_limit_window_seconds: int = Field(default=60, gt=0)
    rate_limit_client_ip_source: Literal["connection", "render"] = "connection"
    max_request_body_bytes: int = Field(default=16_384, gt=0)

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            url = urlsplit(origin)
            port = url.port
            if (
                url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or origin != f"{url.scheme}://{url.netloc}"
                or any(char in origin for char in "*\\") or any(char.isspace() for char in origin)
                or url.netloc.endswith(":") or port == 0
            ):
                raise ValueError("Use exact HTTP(S) origins without credentials, paths, or wildcards.")
        return origins

    @property
    def allows_walking_routes(self) -> bool:
        return self.mode != "demo" and self.walking_routes_enabled

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        defaults = cls()
        return cls(
            mode=os.getenv("RESTAURANT_SOURCE_MODE", defaults.mode),
            cors_origins=[
                origin.strip() for origin in os.getenv("CORS_ORIGINS", ",".join(defaults.cors_origins)).split(",")
                if origin.strip()
            ],
            provider_url=os.getenv("INDIARESTROS_BASE_URL", defaults.provider_url),
            user_agent=os.getenv("INDIARESTROS_USER_AGENT", defaults.user_agent),
            cache_ttl=os.getenv("CACHE_TTL_SECONDS", str(defaults.cache_ttl)),
            demo_fallback=os.getenv("DEMO_FALLBACK_ENABLED", "true"),
            walking_url=os.getenv("WALKING_ROUTER_BASE_URL", defaults.walking_url),
            walking_routes_enabled=os.getenv("WALKING_ROUTES_ENABLED", "true"),
            rate_limit_requests=os.getenv("RATE_LIMIT_REQUESTS", str(defaults.rate_limit_requests)),
            rate_limit_window_seconds=os.getenv("RATE_LIMIT_WINDOW_SECONDS", str(defaults.rate_limit_window_seconds)),
            rate_limit_client_ip_source=os.getenv("RATE_LIMIT_CLIENT_IP_SOURCE", defaults.rate_limit_client_ip_source),
            max_request_body_bytes=os.getenv("MAX_REQUEST_BODY_BYTES", str(defaults.max_request_body_bytes)),
        )
