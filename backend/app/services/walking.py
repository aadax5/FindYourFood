from asyncio import timeout
from collections import OrderedDict
from math import ceil
from time import monotonic

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from app.providers.base import distance_m, retry_seconds
from app.schemas.combos import Location

REQUEST_TIMEOUT_SECONDS = 8


class WalkingRequest(BaseModel):
    stops: list[Location] = Field(min_length=2, max_length=3)

    @field_validator("stops")
    @classmethod
    def local_distinct_stops(cls, stops):
        for index, stop in enumerate(stops):
            for previous in stops[:index]:
                distance = distance_m(previous, stop.latitude, stop.longitude)
                if distance < 15 or distance > 40_100:
                    raise ValueError("Choose distinct restaurant stops within the search area.")
        return stops


class WalkingRoute(BaseModel):
    distance_m: float = Field(gt=0, allow_inf_nan=False)
    duration_s: float = Field(gt=0, allow_inf_nan=False)
    path: list[Location] = Field(min_length=2)


class WalkingService:
    def __init__(self, client: httpx.AsyncClient, base_url: str):
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.cache: OrderedDict[str, tuple[float, WalkingRoute]] = OrderedDict()
        self.next_request = 0.0

    async def route(self, stops: list[Location]) -> WalkingRoute:
        coordinates = ";".join(f"{stop.longitude:.6f},{stop.latitude:.6f}" for stop in stops)
        now = monotonic()
        cached = self.cache.get(coordinates)
        if cached and cached[0] > now:
            self.cache.move_to_end(coordinates)
            return cached[1]
        if now < self.next_request:
            raise HTTPException(429, "Please wait before requesting another walking route.",
                                headers={"Retry-After": str(ceil(self.next_request - now))})
        self.next_request = now + 1.1
        try:
            async with timeout(REQUEST_TIMEOUT_SECONDS):
                response = await self.client.get(
                    f"{self.base_url}/route/v1/driving/{coordinates}",
                    params={"overview": "full", "geometries": "geojson", "radiuses": ";".join(["75"] * len(stops))},
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
            if response.status_code == 429:
                delay = retry_seconds(response.headers.get("Retry-After", "60"))
                self.next_request = monotonic() + delay
                raise HTTPException(429, "Walking directions are temporarily rate limited.",
                                    headers={"Retry-After": str(delay)})
            if response.status_code in (200, 400) and response.json().get("code") in {"NoRoute", "NoSegment"}:
                raise HTTPException(404, "No mapped walking path connects these restaurant locations.")
            response.raise_for_status()
            data = response.json()
            route = data["routes"][0]
            if route["geometry"]["type"] != "LineString":
                raise ValueError("Invalid route geometry")
            result = WalkingRoute(
                path=[Location(latitude=lat, longitude=lon) for lon, lat in route["geometry"]["coordinates"]],
                distance_m=route["distance"], duration_s=route["duration"],
            )
            for endpoint, stop in zip((result.path[0], result.path[-1]), (stops[0], stops[-1])):
                if distance_m(stop, endpoint.latitude, endpoint.longitude) > 80:
                    raise ValueError("Route is too far from a requested stop")
        except (TimeoutError, httpx.HTTPError, ValueError, IndexError, KeyError, TypeError, AttributeError) as error:
            raise HTTPException(503, "Walking directions are unavailable. You can still explore the pins.") from error
        self.cache[coordinates] = (now + 3600, result)
        if len(self.cache) > 128:
            self.cache.popitem(last=False)
        return result
