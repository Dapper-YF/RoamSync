import asyncio
import hashlib
import json
import logging
import math
import time as clock_time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.agent_observation import observed
from app.database import Activity, DayPlan, PlaceCandidate, RouteCache, RouteLeg, Trip, TripPreferences
from app.schemas import CitySuggestionResponse, LocationPoiResponse, PlaceSearchResultResponse


from app.map_transport import (
    MapProviderError, _missing_key_error, _provider_response_error,
    get_json as transport_get_json,
)

logger = logging.getLogger("roamsync.maps")


async def search_amap_cities(query: str) -> list[CitySuggestionResponse]:
    settings = get_settings()
    if not settings.amap_rest_key:
        raise _missing_key_error()
    params = urlencode(
        {
            "key": settings.amap_rest_key,
            "keywords": query,
            "subdistrict": 0,
            "extensions": "base",
        }
    )
    payload = await asyncio.to_thread(
        _get_json, f"https://restapi.amap.com/v3/config/district?{params}"
    )
    if payload.get("status") != "1":
        raise _provider_response_error(payload, "高德城市查询失败")
    results: list[CitySuggestionResponse] = []
    for district in payload.get("districts", [])[:8]:
        center = str(district.get("center", "")).split(",")
        if len(center) != 2 or not district.get("adcode"):
            continue
        citycode = district.get("citycode")
        if isinstance(citycode, list):
            citycode = citycode[0] if citycode else ""
        results.append(
            CitySuggestionResponse(
                name=str(district.get("name") or query),
                adcode=str(district["adcode"]),
                citycode=str(citycode or ""),
                longitude=float(center[0]),
                latitude=float(center[1]),
            )
        )
    logger.info("amap city search success query_length=%s results=%s", len(query), len(results))
    return results


async def search_amap_location_pois(
    query: str,
    city: str,
    accommodation_only: bool = False,
) -> list[LocationPoiResponse]:
    settings = get_settings()
    if not settings.amap_rest_key:
        raise _missing_key_error()
    params: dict[str, object] = {
        "key": settings.amap_rest_key,
        "keywords": query,
        "city": city,
        "citylimit": "true",
        "offset": 12,
        "page": 1,
        "extensions": "all",
    }
    if accommodation_only:
        params["types"] = "100000|120000"
    payload = await asyncio.to_thread(
        _get_json, f"https://restapi.amap.com/v3/place/text?{urlencode(params)}"
    )
    if payload.get("status") != "1":
        raise _provider_response_error(payload, "高德地点搜索失败")
    results: list[LocationPoiResponse] = []
    for poi in payload.get("pois", []):
        location = str(poi.get("location", "")).split(",")
        if len(location) != 2 or not poi.get("id") or not poi.get("name"):
            continue
        biz_ext = poi.get("biz_ext")
        rating_raw = biz_ext.get("rating") if isinstance(biz_ext, dict) else None
        try:
            rating = float(rating_raw) if rating_raw not in (None, "") else None
        except (TypeError, ValueError):
            rating = None
        results.append(
            LocationPoiResponse(
                poi_id=str(poi["id"]),
                name=str(poi["name"]),
                address=str(poi.get("address") or ""),
                district=str(poi.get("adname") or poi.get("business_area") or ""),
                longitude=float(location[0]),
                latitude=float(location[1]),
                type_name=str(poi.get("type") or ""),
                rating=rating,
            )
        )
    logger.info(
        "amap location poi search success category=%s query_length=%s results=%s",
        "accommodation" if accommodation_only else "all",
        len(query),
        len(results),
    )
    return results


def _get_json(url: str) -> dict[str, Any]:
    # Preserve the existing injectable opener/backoff boundary for callers/tests.
    return transport_get_json(url, opener=urlopen, sleep=clock_time.sleep)


@observed("poi", provider="AMap", purpose="POI Search",
    input_summary=lambda args, kwargs: {"query": args[0] if args else kwargs.get("query")},
    output_summary=lambda result: {"result_count": len(result), "places": [{"name": item.name, "provider_place_id": item.provider_place_id} for item in result]})
async def search_amap_places(
    query: str,
    city: str,
    category: str | None = None,
) -> list[PlaceSearchResultResponse]:
    settings = get_settings()
    if not settings.amap_rest_key:
        if not settings.allow_map_estimates:
            raise _missing_key_error()
        return []
    params = urlencode(
        {
            "key": settings.amap_rest_key,
            "keywords": query,
            "city": city,
            "citylimit": "true",
            "offset": 12,
            "page": 1,
            "extensions": "all",
        }
    )
    payload = await asyncio.to_thread(
        _get_json, f"https://restapi.amap.com/v3/place/text?{params}"
    )
    if payload.get("status") != "1":
        raise _provider_response_error(payload, "高德地点搜索失败")

    results: list[PlaceSearchResultResponse] = []
    for poi in payload.get("pois", []):
        location = str(poi.get("location", "")).split(",")
        if len(location) != 2 or not poi.get("id") or not poi.get("name"):
            continue
        item_category = _category_for_type(str(poi.get("type", "")))
        if category is not None and item_category != category:
            continue
        photos = poi.get("photos") or []
        description = str(poi.get("address") or poi.get("type") or "高德地点搜索结果")
        tags = [part for part in str(poi.get("type", "")).split(";")[-2:] if part]
        if photos:
            tags.append("有图片")
        biz_ext = poi.get("biz_ext")
        rating_raw = biz_ext.get("rating") if isinstance(biz_ext, dict) else None
        try:
            rating = min(5.0, max(0.0, float(rating_raw or 0)))
        except (TypeError, ValueError):
            rating = 0.0
        results.append(
            PlaceSearchResultResponse(
                provider_place_id=str(poi["id"]),
                name=str(poi["name"]),
                category=item_category,
                neighborhood=str(poi.get("adname") or poi.get("business_area") or city),
                description=description[:500],
                longitude=float(location[0]),
                latitude=float(location[1]),
                suggested_duration_minutes=_duration_for_category(item_category),
                estimated_cost_fen=_cost_for_category(item_category),
                rating=rating,
                tags=tags or ["高德搜索"],
                source_url=f"https://www.amap.com/search?id={poi['id']}",
            )
        )
    logger.info("amap poi search success query_length=%s results=%s", len(query), len(results))
    return results


async def recalculate_day_route(
    session: AsyncSession,
    day_plan_id: uuid.UUID,
    mode: str = "walk",
    *, adjust_times: bool = False, route_results: list | None = None,
) -> None:
    day = await session.get(DayPlan, day_plan_id)
    if day is not None:
        day.route_mode = mode
    rows = list(
        (
            await session.execute(
                select(Activity, PlaceCandidate)
                .join(PlaceCandidate, Activity.place_candidate_id == PlaceCandidate.id)
                .where(Activity.day_plan_id == day_plan_id)
                .order_by(Activity.position)
            )
        ).tuples()
    )
    await session.execute(delete(RouteLeg).where(RouteLeg.day_plan_id == day_plan_id))
    if not rows:
        return

    first_activity = rows[0][0]
    current = datetime.combine(datetime.today().date(), first_activity.scheduled_time)
    for position, ((from_activity, origin), (to_activity, destination)) in enumerate(
        zip(rows, rows[1:], strict=False)
    ):
        result = route_results[position] if route_results is not None else await resolve_route_result(session, origin, destination, mode)
        session.add(
            RouteLeg(
                day_plan_id=day_plan_id,
                from_activity_id=from_activity.id,
                to_activity_id=to_activity.id,
                position=position,
                mode=mode,
                distance_meters=result.distance_meters,
                duration_minutes=result.duration_minutes,
                provider=result.provider,
                is_estimated=result.is_estimated,
                path=result.path or [],
                alternatives=result.alternatives or [],
            )
        )
        suggested_start = current + timedelta(
            minutes=from_activity.duration_minutes + result.duration_minutes
        )
        if not adjust_times:
            current = datetime.combine(datetime.today().date(), to_activity.scheduled_time)
            continue
        existing_start = datetime.combine(datetime.today().date(), to_activity.scheduled_time)
        if to_activity.schedule_locked:
            if suggested_start > existing_start:
                raise MapProviderError("调整会影响固定活动，请先核对取舍", code="schedule_conflict", status_code=422)
            current = datetime.combine(datetime.today().date(), to_activity.scheduled_time)
        else:
            current = max(suggested_start, existing_start)
            if current.date() != datetime.today().date():
                raise MapProviderError("调整超出当天范围", code="schedule_conflict", status_code=422)
            to_activity.scheduled_time = current.time().replace(second=0, microsecond=0)
    if adjust_times:
        await validate_day_time_bounds(session, day_plan_id)


async def validate_day_time_bounds(session, day_plan_id):
    """Deterministic bounds for an explicitly authorized forward repair."""
    await session.flush()
    day = await session.get(DayPlan, day_plan_id)
    pref = await session.get(TripPreferences, day.trip_id) if day else None
    activities = list((await session.scalars(select(Activity).where(Activity.day_plan_id == day_plan_id).order_by(Activity.position))).all())
    minutes = lambda value: value.hour * 60 + value.minute
    from app.day_availability import effective_day_window
    bounds = effective_day_window(day, pref) if pref else None
    for item in activities:
        start, end = minutes(item.scheduled_time), minutes(item.scheduled_time) + item.duration_minutes
        if end > 24 * 60 or bounds and (start < minutes(bounds[0]) or end > minutes(bounds[1])):
            raise MapProviderError("调整超出当天可用时间，请核对后使用调整建议", code="schedule_conflict", status_code=422)


async def resolve_route_result(
    session: AsyncSession,
    origin: PlaceCandidate,
    destination: PlaceCandidate,
    mode: str,
) -> RouteCache:
    from app.account_scope import account_mode_enabled
    cache_key = route_cache_key(origin, destination, mode)
    persist_cache = not account_mode_enabled()
    cached = await session.get(RouteCache, cache_key) if persist_cache else None
    now = datetime.now(UTC)
    settings = get_settings()
    if usable_route_cache(cached, now, settings):
        logger.info("amap route cache hit mode=%s", mode)
        return cached
    trip = await session.get(Trip, origin.trip_id)
    evidence = await fetch_route_evidence(origin, destination, mode,
        trip.destination_citycode or trip.destination if trip else "")
    if cached is None:
        cached = RouteCache(cache_key=cache_key)
        if persist_cache:
            session.add(cached)
    for key, value in evidence.cache_values(mode).items():
        setattr(cached, key, value)
    return cached


def route_cache_key(origin, destination, mode: str) -> str:
    return hashlib.sha256(
        f"{float(origin.longitude):.5f},{float(origin.latitude):.5f}:"
        f"{float(destination.longitude):.5f},{float(destination.latitude):.5f}:{mode}".encode()
    ).hexdigest()


@dataclass(frozen=True)
class RoutePlace:
    id: uuid.UUID
    trip_id: uuid.UUID
    name: str
    longitude: float
    latitude: float

    @classmethod
    def from_place(cls, place: PlaceCandidate):
        return cls(place.id, place.trip_id, place.name, float(place.longitude), float(place.latitude))


def usable_route_cache(cached, now, settings) -> bool:
    return (
        cached is not None
        and cached.expires_at > now
        and (cached.is_estimated or bool(cached.path))
        and (not cached.is_estimated or (settings.allow_map_estimates and not settings.amap_rest_key))
    )


@dataclass(frozen=True)
class RouteEvidence:
    distance_meters: int
    duration_minutes: int
    provider: str
    is_estimated: bool
    path: list
    alternatives: list
    expires_at: datetime

    def cache_values(self, mode: str) -> dict:
        return {"mode": mode, **{key: getattr(self, key) for key in self.__dataclass_fields__}}


async def fetch_route_evidence(origin, destination, mode: str, city: str) -> RouteEvidence:
    """Network-only boundary. Inputs contain coordinates; no ORM/session access."""
    settings = get_settings()

    result = None
    if settings.amap_rest_key:
        try:
            result = await _fetch_amap_route(
                origin, destination, mode, city,
            )
        except MapProviderError:
            if not settings.allow_map_estimates:
                raise
    elif not settings.allow_map_estimates:
        raise _missing_key_error()
    distance, duration, provider, estimated, path, alternatives = result or _estimated_route(
        origin, destination, mode
    )
    logger.info(
        "amap route resolved mode=%s provider=%s estimated=%s",
        mode,
        provider,
        estimated,
    )
    return RouteEvidence(distance, duration, provider, estimated, path, alternatives,
        datetime.now(UTC) + timedelta(seconds=settings.route_cache_ttl_seconds))


async def resolve_detached_route_result(sessions, origin, destination, mode: str, city: str) -> RouteEvidence:
    """Read cache, release connection, fetch, then upsert cache independently."""
    key = route_cache_key(origin, destination, mode)
    async with sessions() as reader:
        cached = await reader.get(RouteCache, key)
        if usable_route_cache(cached, datetime.now(UTC), get_settings()):
            return RouteEvidence(**{name: getattr(cached, name) for name in RouteEvidence.__dataclass_fields__})
    evidence = await fetch_route_evidence(origin, destination, mode, city)
    async with sessions() as writer:
        values = evidence.cache_values(mode)
        await writer.execute(insert(RouteCache).values(cache_key=key, **values)
            .on_conflict_do_update(index_elements=[RouteCache.cache_key], set_=values))
        await writer.commit()
    return evidence


async def _fetch_amap_route(
    origin: PlaceCandidate, destination: PlaceCandidate, mode: str, city: str
) -> tuple[int, int, str, bool, list[list[float]], list[dict[str, Any]]]:
    settings = get_settings()
    if mode == "transit":
        # Both the assistant/discovery and the persisted Planner must use the
        # same exact city resolution and nested transit evidence parser.
        # Keep this caller's transport seam and adapt only the public result.
        from app.place_content.contracts import GeoPoint, RouteQuery
        from app.place_content.provider import AMapContentProvider
        if not isinstance(city, str) or not city.strip():
            raise MapProviderError("公交查询需要明确城市", code="map_city_required", status_code=422)
        async def request(url):
            return await asyncio.to_thread(_get_json, url)
        result = await AMapContentProvider(settings.amap_rest_key, request).route(RouteQuery(
            origin=GeoPoint(longitude=float(origin.longitude), latitude=float(origin.latitude)),
            destination=GeoPoint(longitude=float(destination.longitude), latitude=float(destination.latitude)),
            mode="transit", city=city))
        return (result.distance_meters, max(1, math.ceil(result.duration_seconds / 60)),
            "AMap Route 2.0", False, [[point.longitude, point.latitude] for point in result.path], [])
    path = {
        "walk": "walking",
        "driving": "driving",
    }[mode]
    params: dict[str, object] = {
        "key": settings.amap_rest_key,
        "origin": f"{origin.longitude},{origin.latitude}",
        "destination": f"{destination.longitude},{destination.latitude}",
        "show_fields": "cost,navi,polyline",
    }
    if mode == "walk":
        params["alternative_route"] = 3
    elif mode == "driving":
        params["strategy"] = 32
    payload = await asyncio.to_thread(
        _get_json,
        f"https://restapi.amap.com/v5/direction/{path}?{urlencode(params)}",
    )
    if payload.get("status") != "1":
        raise _provider_response_error(payload, "高德路线计算失败")
    route = payload.get("route") or {}
    paths = route.get("paths") or route.get("transits") or []
    if not paths:
        raise MapProviderError("高德未返回可用路线", code="map_route_unavailable")
    candidates = [_parse_route_path(item, route) for item in paths]
    candidates = [candidate for candidate in candidates if candidate is not None]
    if not candidates:
        raise MapProviderError("高德路线数据不完整")
    candidates.sort(key=lambda candidate: (candidate[0], candidate[1]))
    distance, duration, geometry = candidates[0]
    alternatives = [
        {
            "distance_meters": item_distance,
            "duration_minutes": item_duration,
            "path": item_geometry,
        }
        for item_distance, item_duration, item_geometry in candidates[1:3]
    ]
    return distance, duration, "AMap Route 2.0", False, geometry, alternatives


def _parse_route_path(
    item: dict[str, Any], route: dict[str, Any]
) -> tuple[int, int, list[list[float]]] | None:
    cost = item.get("cost") if isinstance(item.get("cost"), dict) else {}
    distance = _positive_int(item.get("distance") or route.get("distance"))
    duration_seconds = _positive_int(item.get("duration") or cost.get("duration"))
    geometry = _collect_geometry(item)
    if distance <= 0 or duration_seconds <= 0 or len(geometry) < 2:
        return None
    return distance, max(1, math.ceil(duration_seconds / 60)), geometry


def _positive_int(value: Any) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _collect_geometry(value: Any) -> list[list[float]]:
    points: list[list[float]] = []

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            polyline = node.get("polyline")
            if isinstance(polyline, dict):
                polyline = polyline.get("polyline")
            if isinstance(polyline, str):
                for pair in polyline.split(";"):
                    parts = pair.split(",")
                    if len(parts) != 2:
                        continue
                    try:
                        point = [float(parts[0]), float(parts[1])]
                    except ValueError:
                        continue
                    if not points or points[-1] != point:
                        points.append(point)
            for key, child in node.items():
                if key != "polyline":
                    visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)

    visit(value)
    return points


def _estimated_route(
    origin: PlaceCandidate, destination: PlaceCandidate, mode: str
) -> tuple[int, int, str, bool, list[list[float]], list[dict[str, Any]]]:
    lat1, lat2 = map(math.radians, [float(origin.latitude), float(destination.latitude)])
    dlat = lat2 - lat1
    dlon = math.radians(float(destination.longitude) - float(origin.longitude))
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    straight = 6_371_000 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    factor = {"walk": 1.25, "transit": 1.45, "driving": 1.35}[mode]
    speed = {"walk": 75, "transit": 350, "driving": 500}[mode]
    distance = max(100, round(straight * factor))
    return distance, max(2, math.ceil(distance / speed)), "RoamSync Estimate", True, [], []


def _category_for_type(value: str) -> str:
    if any(word in value for word in ("餐饮", "美食", "咖啡")):
        return "food"
    if any(word in value for word in ("购物", "商场")):
        return "shopping"
    if any(word in value for word in ("博物馆", "美术馆", "文化", "寺庙")):
        return "culture"
    if any(word in value for word in ("公园", "山", "湖", "自然")):
        return "nature"
    return "sight"


def _duration_for_category(category: str) -> int:
    return {"food": 75, "shopping": 90, "culture": 120, "nature": 120}.get(category, 90)


def _cost_for_category(category: str) -> int:
    return {"food": 8000, "shopping": 5000, "culture": 3000, "nature": 1000}.get(category, 3000)
