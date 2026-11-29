import asyncio
import math
import re
import json
from pathlib import Path
from datetime import UTC, datetime, timedelta
from typing import Any, Awaitable, Callable
from urllib.parse import urlencode
from uuid import UUID, uuid5

from app.map_transport import MapProviderError, get_json, _missing_key_error, _provider_response_error
from .contracts import ExternalRef, GeoPoint, Place, PlaceRef, Price, RouteQuery, RouteResult, SearchQuery, SearchResponse, Source

# Public, immutable namespace; never derive identity from name or coordinates.
PLACE_NAMESPACE = UUID("0ae98ec6-5e5d-4696-9877-8656a8b74b15")
REVIEWED_ALIASES = json.loads(Path(__file__).with_name('reviewed_aliases.json').read_text(encoding='utf-8'))
TYPE_CODES = {"attraction": "110000", "food": "050000", "lodging": "100000"}


def stable_place_id(provider_id: str) -> UUID:
    return uuid5(PLACE_NAMESPACE, f"amap:poi:{provider_id}")


def text_value(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def alias_values(value: Any, canonical_name: str) -> list[str]:
    # AMap returns alias as either one provider string or an array. Preserve each
    # supplied value intact; punctuation is provider data, not a delimiter rule.
    candidates = value if isinstance(value, list) else [value]
    aliases = []
    seen = {canonical_name.casefold()}
    for candidate in candidates:
        alias = text_value(candidate)
        if not alias or len(alias) > 200 or alias.casefold() in seen:
            continue
        aliases.append(alias)
        seen.add(alias.casefold())
        if len(aliases) == 20:
            break
    return aliases


def number(value: Any) -> float | None:
    if isinstance(value, (list, dict, bool)) or value is None:
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def normalize_poi(poi: dict, fetched_at: datetime | None = None) -> Place | None:
    provider_id, name = text_value(poi.get("id")), text_value(poi.get("name"))
    if not provider_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", provider_id) or not name:
        return None
    try:
        longitude, latitude = str(poi.get("location", "")).split(",")
        point = GeoPoint(longitude=float(longitude), latitude=float(latitude))
    except (ValueError, TypeError):
        return None
    type_code = text_value(poi.get("typecode")) or ""
    provider_type = text_value(poi.get("type"))
    category = {"05": "food", "10": "lodging", "11": "attraction"}.get(type_code[:2], "other")
    if category == "other" and provider_type:
        category = next((c for c, word in [("food", "餐饮"), ("lodging", "住宿"), ("attraction", "风景名胜")] if word in provider_type), "other")
        # Cultural venues are classified under science/education by AMap,
        # but are visit destinations in our smaller public category model.
        if category == 'other' and set(provider_type.split(';')) & {'博物馆', '美术馆', '展览馆'}:
            category = 'attraction'
    biz = poi.get("business") if isinstance(poi.get("business"), dict) else (poi.get("biz_ext") if isinstance(poi.get("biz_ext"), dict) else {})
    rating = number(biz.get("rating"))
    # AMap's empty/zero sentinel is not a verified zero-star review.
    rating = rating if rating is not None and 0 < rating <= 5 else None
    cost = number(biz.get("cost"))
    # Hotel average consumption is NOT a room-night quote; do not project it.
    price = Price(amount=cost) if category == "food" and cost is not None and cost > 0 else None
    now = fetched_at or datetime.now(UTC)
    place = Place(
        ref=PlaceRef(place_id=stable_place_id(provider_id), external_ref=ExternalRef(provider_place_id=provider_id)),
        name=name, category=category, provider_type=provider_type, aliases=alias_values(poi.get("alias"), name),
        address=text_value(poi.get("address")), city=text_value(poi.get("cityname")), district=text_value(poi.get("adname")),
        location=point, rating=rating, rating_status="provided" if rating is not None else "unknown",
        opening_hours_reference=text_value(biz.get("opentime_week")) or text_value(biz.get("opentime_today")),
        provider_tags=[p.strip() for p in str(biz.get("tag") or "").split(",") if p.strip()][:12],
        price=price, price_status="provider_reference" if price else "unknown",
        image_status="withheld_pending_license" if isinstance(poi.get("photos"), list) and poi["photos"] else "missing",
        source=Source(source_url=f"https://www.amap.com/search?id={provider_id}", fetched_at=now, expires_at=now + timedelta(hours=1)),
    )
    for entry in REVIEWED_ALIASES:
        if (provider_id == entry['provider_place_id'] and name == entry['name'] and place.city == entry['city']
            and abs(point.longitude-entry['longitude']) < .002 and abs(point.latitude-entry['latitude']) < .002):
            place = place.model_copy(update={'aliases': list(dict.fromkeys([*place.aliases, *entry['aliases']]))[:20]})
    from .images import project_images
    return project_images(place)


class AMapContentProvider:
    def __init__(self, key: str, request: Callable[[str], Awaitable[dict]] | None = None):
        self.key = key
        self.request = request

    async def _request(self, path: str, params: dict) -> dict:
        if not self.key:
            raise _missing_key_error()
        url = f"https://restapi.amap.com/{path}?{urlencode({'key': self.key, **params})}"
        payload = await self.request(url) if self.request else await asyncio.to_thread(get_json, url)
        if not isinstance(payload, dict):
            raise MapProviderError("高德响应格式无效", code="map_invalid_response")
        if payload.get("status") != "1":
            raise _provider_response_error(payload, "高德内容查询失败")
        return payload

    async def search(self, query: SearchQuery) -> SearchResponse:
        keyword = query.query.strip()
        params = {"keywords": keyword, "offset": query.page_size, "page": query.page, "extensions": "all"}
        # AMap can broaden keywords+types into a city-wide category result.
        # Keep named lookup relevance at the provider; apply its actual POI
        # categories locally instead of presenting unrelated category hits.
        if query.category and not keyword:
            params["types"] = TYPE_CODES[query.category]
        if query.city:
            params.update(city=query.city, citylimit="true")
        path = "v3/place/text"
        if query.center:
            path = "v3/place/around"
            params.update(location=f"{query.center.longitude},{query.center.latitude}", radius=query.radius_meters, sortrule="distance")
        payload = await self._request(path, params)
        raw = payload.get("pois")
        if not isinstance(raw, list):
            raise MapProviderError("高德地点列表格式无效", code="map_invalid_response")
        normalized = [place for poi in raw if isinstance(poi, dict) and (place := normalize_poi(poi)) is not None]
        if raw and not normalized:
            raise MapProviderError("高德地点缺少可靠身份或坐标", code="map_invalid_response")
        items = [place for place in normalized if not query.category or place.category == query.category] if keyword else normalized
        # total remains the provider's keyword count before local filtering.
        # A filtered-empty page is not evidence that later pages have no hits.
        count = number(payload.get("count"))
        return SearchResponse(items=items, total=int(count) if count is not None else None,
            provider_returned_count=len(raw), page=query.page, page_size=query.page_size,
            status="ok" if items else "empty")

    async def detail(self, ref: PlaceRef) -> Place | None:
        payload = await self._request("v3/place/detail", {"id": ref.external_ref.provider_place_id, "extensions": "all"})
        raw = payload.get("pois")
        if not isinstance(raw, list):
            raise MapProviderError("高德详情格式无效", code="map_invalid_response")
        for poi in raw:
            if isinstance(poi, dict) and poi.get("id") == ref.external_ref.provider_place_id:
                place = normalize_poi(poi)
                if place is not None:
                    return place
        if raw:
            raise MapProviderError("高德详情身份或坐标不确定", code="place_identity_uncertain")
        return None

    async def route(self, query: RouteQuery) -> RouteResult:
        if query.mode == "transit":
            return await self._transit_route(query)
        mode = "walking" if query.mode == "walk" else "driving"
        payload = await self._request(f"v5/direction/{mode}", {
            "origin": f"{query.origin.longitude},{query.origin.latitude}",
            "destination": f"{query.destination.longitude},{query.destination.latitude}",
            "show_fields": "cost,polyline",
        })
        route = payload.get("route")
        paths = route.get("paths") if isinstance(route, dict) else None
        if not isinstance(paths, list) or not paths:
            raise MapProviderError("高德未返回可用路线", code="map_route_unavailable", status_code=404)
        for path in paths:
            if not isinstance(path, dict):
                continue
            cost = path.get("cost") if isinstance(path.get("cost"), dict) else {}
            distance, duration = number(path.get("distance")), number(cost.get("duration", path.get("duration")))
            points = []
            try:
                for step in path.get("steps", []):
                    for pair in (step.get("polyline") or "").split(";"):
                        if not pair:
                            continue
                        lng, lat = pair.split(",")
                        point = GeoPoint(longitude=float(lng), latitude=float(lat))
                        if not points or points[-1] != point:
                            points.append(point)
            except (ValueError, TypeError, AttributeError):
                continue
            if distance is None or duration is None or len(points) < 2:
                continue
            now = datetime.now(UTC)
            return RouteResult(origin=query.origin, destination=query.destination, mode=query.mode,
                distance_meters=math.ceil(distance), duration_seconds=math.ceil(duration), path=points,
                source=Source(source_url="https://lbs.amap.com/api/webservice/guide/api/newroute", fetched_at=now, expires_at=now + timedelta(minutes=5)))
        raise MapProviderError("高德路线数据不完整", code="map_invalid_response")

    async def _transit_route(self, query: RouteQuery) -> RouteResult:
        # Reuse the existing AMap nested geometry parser, while preserving this
        # provider's injected transport and key. Never enter the estimates port.
        from app.maps_service import _collect_geometry
        if not query.city:
            raise MapProviderError("公交查询需要明确城市", code="map_city_required", status_code=422)
        city1 = await self._transit_city_code(query.city)
        city2 = city1 if not query.destination_city or query.destination_city == query.city else await self._transit_city_code(query.destination_city)
        departure = {}
        if query.departure_at is not None:
            from zoneinfo import ZoneInfo
            local = query.departure_at.astimezone(ZoneInfo('Asia/Shanghai'))
            departure = {'date':local.date().isoformat(), 'time':f'{local.hour}-{local.minute:02d}'}
        payload = await self._request("v5/direction/transit/integrated", {
            "origin": f"{query.origin.longitude},{query.origin.latitude}",
            "destination": f"{query.destination.longitude},{query.destination.latitude}",
            "city1": city1, "city2": city2,
            "strategy": 0, "AlternativeRoute": 3, "show_fields": "cost,navi,polyline",
            **departure,
        })
        route = payload.get("route")
        paths = route.get("transits") if isinstance(route, dict) else None
        if isinstance(paths, list) and not paths:
            raise MapProviderError("高德未返回可用公交路线", code="map_route_unavailable", status_code=404)
        if not isinstance(paths, list):
            raise MapProviderError("高德公交路线格式无效", code="map_invalid_response")
        for path in paths:
            if not isinstance(path, dict):
                continue
            cost = path.get("cost") if isinstance(path.get("cost"), dict) else {}
            distance, duration = number(path.get("distance") or route.get("distance")), number(cost.get("duration", path.get("duration")))
            segments = path.get("segments")
            if distance is None or distance <= 0 or duration is None or duration <= 0 or not isinstance(segments, list) or not segments:
                continue
            try:
                points = [GeoPoint(longitude=point[0], latitude=point[1]) for point in _collect_geometry(path)]
            except (ValueError, TypeError, OverflowError):
                continue
            if len(points) < 2:
                continue
            steps, walking_seconds, walking_known, has_transit = [], 0, True, False
            for segment in segments:
                if not isinstance(segment, dict):
                    walking_known = False
                    continue
                walking = segment.get("walking")
                if isinstance(walking, dict):
                    walking_cost = walking.get("cost") if isinstance(walking.get("cost"), dict) else {}
                    seconds = number(walking_cost.get("duration", walking.get("duration")))
                    if seconds is None and isinstance(walking.get("steps"), list) and walking["steps"]:
                        durations = []
                        for step in walking["steps"]:
                            if not isinstance(step, dict):
                                break
                            step_cost = step.get("cost") if isinstance(step.get("cost"), dict) else {}
                            step_duration = number(step_cost.get("duration", step.get("duration")))
                            if step_duration is None:
                                break
                            durations.append(step_duration)
                        if len(durations) == len(walking["steps"]):
                            seconds = sum(durations)
                    if seconds is None:
                        walking_known = False
                    else:
                        walking_seconds += math.ceil(seconds)
                        if seconds > 0:
                            steps.append(f"步行约{math.ceil(seconds / 60)}分钟")
                else:
                    walking_known = False
                bus = segment.get("bus")
                buslines = bus.get("buslines") if isinstance(bus, dict) else []
                if isinstance(buslines, list) and buslines:
                    line = next((line for line in buslines if isinstance(line, dict) and text_value(line.get("name"))), None)
                    if line:
                        has_transit = True
                        boarding = line.get("departure_stop") if isinstance(line.get("departure_stop"), dict) else {}
                        alighting = line.get("arrival_stop") if isinstance(line.get("arrival_stop"), dict) else {}
                        departure, arrival = text_value(boarding.get("name")), text_value(alighting.get("name"))
                        steps.append(f"{line['name'].strip()}" + (f"：{departure} → {arrival}" if departure and arrival else ""))
                railway = segment.get("railway")
                if isinstance(railway, dict) and text_value(railway.get("name")):
                    has_transit = True
                    steps.append(railway["name"].strip())
            # A walking-only path is not evidence that public transit exists.
            if not has_transit or len(steps) > 100 or (walking_known and walking_seconds > math.ceil(duration)):
                continue
            now = datetime.now(UTC)
            return RouteResult(origin=query.origin, destination=query.destination, mode="transit",
                distance_meters=math.ceil(distance), duration_seconds=math.ceil(duration), path=points,
                transit_steps=steps, walking_duration_seconds=walking_seconds if walking_known else None,
                source=Source(source_url="https://lbs.amap.com/api/webservice/guide/api/newroute",
                    fetched_at=now, expires_at=now + timedelta(minutes=5)))
        raise MapProviderError("高德公交路线数据不完整", code="map_invalid_response")

    async def _transit_city_code(self, city: str) -> str:
        # The shared city suggestion service uses this same district endpoint,
        # but binds a global key/transport and returns suggestions. This port
        # must keep its own transport and require one exact city identity.
        city = city.strip()
        valid_code = lambda value: bool(isinstance(value, str) and re.fullmatch(r"(?:[0-9]{3,4}|[0-9]{6})", value) and int(value))
        if valid_code(city):
            return city
        if not city or city.isdecimal():
            raise MapProviderError("公交城市代码无效，请重新确认所在城市", code="map_city_unresolved", status_code=422)
        payload = await self._request("v3/config/district", {"keywords": city, "subdistrict": 0, "extensions": "base"})
        districts = payload.get("districts")
        if not isinstance(districts, list) or len(districts) > 8:
            raise MapProviderError("高德城市查询格式无效", code="map_invalid_response")
        matches = []
        for district in districts:
            if not isinstance(district, dict):
                continue
            name = text_value(district.get("name"))
            if not name or name.removesuffix("市") != city.removesuffix("市"):
                continue
            citycode = district.get("citycode")
            if isinstance(citycode, list):
                citycode = citycode[0] if len(citycode) == 1 else None
            citycode = text_value(citycode)
            level = text_value(district.get("level"))
            if level != "city" and not (level == "province" and name in {"北京市", "上海市", "天津市", "重庆市"} and valid_code(citycode)):
                continue
            adcode = text_value(district.get("adcode"))
            code = adcode if adcode and re.fullmatch(r"[1-9][0-9]{5}", adcode) else citycode if valid_code(citycode) else None
            matches.append(code)
        if len(matches) > 1:
            raise MapProviderError("城市名称对应多个地点，请确认完整城市名后重试", code="map_city_ambiguous", status_code=422)
        if len(matches) != 1 or matches[0] is None:
            raise MapProviderError("未能确认公交所需的城市代码，请确认城市名称后重试", code="map_city_unresolved", status_code=422)
        return matches[0]
