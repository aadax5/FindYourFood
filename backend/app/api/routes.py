from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from app.providers.base import ProviderError, RateLimited
from app.schemas.combos import ComboRequest, ComboResponse, DemoArea, NearbyQuery, NearbyResponse
from app.services.combos import generate
from app.services.discovery import DiscoveryService
from app.services.walking import WalkingRequest, WalkingRoute

router = APIRouter(prefix="/api/v1")


def service(request: Request) -> DiscoveryService:
    return request.app.state.discovery


def provider_http_error(error: ProviderError) -> HTTPException:
    headers = {"Retry-After": str(error.retry_after)} if isinstance(error, RateLimited) else None
    return HTTPException(status_code=503, detail=str(error), headers=headers)


@router.get("/health")
async def health(request: Request):
    return {"status": "ok", "source_mode": service(request).mode}


@router.get("/demo/areas", response_model=list[DemoArea])
async def demo_areas(request: Request):
    return [service(request).demo.area]


@router.get("/demo/status")
async def demo_status(request: Request):
    demo = service(request).demo
    return {"available": bool(demo.restaurants), "restaurant_count": len(demo.restaurants)}


@router.get("/locations/nearby", response_model=NearbyResponse)
async def nearby(
    request: Request,
    query: Annotated[NearbyQuery, Query()],
):
    try:
        data = await service(request).discover(query, query.radius_m, query.source_mode)
    except ProviderError as error:
        raise provider_http_error(error) from error
    return NearbyResponse(
        source_mode=data.source, notice=data.notice,
        search_location=data.location, restaurants=data.restaurants,
    )


@router.post("/combos/generate", response_model=ComboResponse)
async def combos(body: ComboRequest, request: Request):
    try:
        data = await service(request).discover(body.location, body.radius_m, body.source_mode, body)
    except ProviderError as error:
        raise provider_http_error(error) from error
    results, partial, orders, partial_orders, reason = generate(
        body, data.source, data.restaurants, data.items,
    )
    lowest_prices = {}
    for item in data.items:
        price = item.price_paise
        if price is not None and price < lowest_prices.get(item.restaurant_id, float("inf")):
            lowest_prices[item.restaurant_id] = price
    return ComboResponse(
        source_mode=data.source, notice=data.notice, search_location=data.location,
        restaurants=data.restaurants, lowest_prices_paise=lowest_prices,
        demo_area=data.demo_area, budget_paise=body.budget_paise, results=results,
        partial_results=partial, orderings=orders, partial_orderings=partial_orders, empty_reason=reason,
        walking_routes_enabled=request.app.state.walking is not None,
    )


@router.post("/routes/walking", response_model=WalkingRoute)
async def walking_route(body: WalkingRequest, request: Request):
    walking = request.app.state.walking
    if walking is None:
        raise HTTPException(status_code=403, detail="Walking directions are disabled on this deployment.")
    return await walking.route(body.stops)
