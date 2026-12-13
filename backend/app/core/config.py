import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from app.schemas.combos import SourceMode


class Settings(BaseModel):
    mode: SourceMode = "auto"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    provider_url: str = "https://indiarestros.com/api/v1"
    user_agent: str = "BudgetBite/0.1"
    cache_ttl: int = Field(default=3600, ge=0)
    demo_fallback: bool = True
    walking_url: str = "https://routing.openstreetmap.de/routed-foot"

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
        )
