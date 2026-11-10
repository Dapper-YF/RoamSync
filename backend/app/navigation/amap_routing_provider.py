"""Navigation adapter over the existing, non-estimating AMap content port."""
from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime, timedelta

from app.map_transport import MapProviderError
from app.place_content.contracts import GeoPoint, RouteQuery
from app.place_content.provider import AMapContentProvider
from app.navigation.providers import RoutingCoordinate, RoutingProviderError, RoutingRequest, RoutingResult


class AMapRoutingProvider:
    def __init__(self, provider: AMapContentProvider):
        self.provider = provider

    async def route(self, request: RoutingRequest) -> RoutingResult:
        # Formal places and NavigationSession geometry are GCJ02. Android's
        # location boundary performs its declared WGS84 conversion before ingest.
        # Never relabel a WGS84 coordinate as GCJ02 or infer a current GPS fix
        # from the planned departure place.
        if request.coordinate_system.lower() != 'gcj02':
            raise RoutingProviderError('导航路线需要已转换的 GCJ02 坐标', code='routing_coordinate_system')
        now = datetime.now(UTC)
        captured = request.origin_observed_at
        if request.origin_source != 'real_gps' or captured is None or captured.tzinfo is None:
            raise RoutingProviderError('请先获取并同步当前位置，再刷新路线', code='routing_location_required')
        age = (now - captured.astimezone(UTC)).total_seconds()
        if age < -5 or age > 120:
            raise RoutingProviderError('当前位置已过期，请重新定位后刷新路线', code='routing_location_stale')
        accuracy = request.origin_accuracy_meters
        if accuracy is None or not math.isfinite(accuracy) or accuracy < 0 or accuracy > 100:
            raise RoutingProviderError('当前位置精度不足，请重新定位后刷新路线', code='routing_location_inaccurate')
        if request.travel_mode == 'transit' and not request.city:
            raise RoutingProviderError('公交路线需要明确所在城市', code='routing_city_required')
        try:
            query = RouteQuery(
                origin=GeoPoint(longitude=request.origin.longitude, latitude=request.origin.latitude),
                destination=GeoPoint(longitude=request.destination.longitude, latitude=request.destination.latitude),
                mode=request.travel_mode, city=request.city,
            )
            async with asyncio.timeout(30):
                result = await self.provider.route(query)
            if result.source.freshness != 'fresh' or result.source.expires_at <= datetime.now(UTC):
                raise RoutingProviderError('路线信息已过期，请重新查询', code='routing_result_stale')
            return RoutingResult(
                distance_meters=result.distance_meters,
                duration_minutes=math.ceil(result.duration_seconds / 60),
                eta=result.source.fetched_at + timedelta(seconds=result.duration_seconds),
                provider=result.source.provider,
                provider_metadata={
                    'source_url': result.source.source_url,
                    'fetched_at': result.source.fetched_at.isoformat(),
                    'expires_at': result.source.expires_at.isoformat(),
                    'duration_seconds': result.duration_seconds,
                    'duration_semantics': result.duration_semantics,
                    'coordinate_system': 'gcj02',
                },
                path=tuple(RoutingCoordinate(point.longitude, point.latitude) for point in result.path),
            )
        except MapProviderError as exc:
            raise RoutingProviderError(str(exc), code=exc.code) from exc
        except TimeoutError as exc:
            raise RoutingProviderError('路线查询超时，请稍后重试', code='routing_timeout') from exc
        except (ValueError, TypeError) as exc:
            raise RoutingProviderError('路线输入或返回信息不完整，请重新核对', code='routing_invalid_data') from exc
