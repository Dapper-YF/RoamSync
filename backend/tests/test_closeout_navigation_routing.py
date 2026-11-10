import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from app.map_transport import MapProviderError
from app.navigation.amap_routing_provider import AMapRoutingProvider
from app.navigation.providers import RoutingCoordinate, RoutingProviderError, RoutingRequest
from app.place_content.contracts import RouteResult, Source
from app.place_content.provider import AMapContentProvider


def request(**changes):
    now = datetime.now(UTC)
    original = RoutingRequest(RoutingCoordinate(120.1, 30.2), RoutingCoordinate(120.2, 30.3),
        'walk', now, 'gcj02', '杭州市', now, 8.0, 'real_gps')
    return replace(original, **changes)


@pytest.mark.parametrize('mode,path', [('walk', 'walking'), ('driving', 'driving')])
def test_adapter_reuses_real_parser_preserves_gcj_geometry_and_second_precision(mode, path):
    calls = []
    async def transport(url):
        calls.append(url)
        return {'status': '1', 'route': {'paths': [{'distance': '888', 'cost': {'duration': '121'},
            'steps': [{'polyline': '120.1,30.2;120.15,30.25;120.2,30.3'}]}]}}
    result = asyncio.run(AMapRoutingProvider(AMapContentProvider('test-key', transport)).route(request(travel_mode=mode)))
    assert len(calls) == 1 and urlparse(calls[0]).path.endswith('/'+path)
    assert parse_qs(urlparse(calls[0]).query)['origin'] == ['120.1,30.2']
    assert result.distance_meters == 888 and result.duration_minutes == 3
    assert result.path[1] == RoutingCoordinate(120.15, 30.25)
    assert result.eta - datetime.fromisoformat(result.provider_metadata['fetched_at']) == timedelta(seconds=121)
    assert result.provider_metadata['coordinate_system'] == 'gcj02'


@pytest.mark.parametrize('changes,code', [
    ({'coordinate_system': 'wgs84'}, 'routing_coordinate_system'),
    ({'origin_observed_at': None}, 'routing_location_required'),
    ({'origin_source': 'simulation'}, 'routing_location_required'),
    ({'origin_source': None}, 'routing_location_required'),
    ({'origin_observed_at': timedelta(minutes=-3)}, 'routing_location_stale'),
    ({'origin_observed_at': timedelta(minutes=1)}, 'routing_location_stale'),
    ({'origin_accuracy_meters': None}, 'routing_location_inaccurate'),
    ({'origin_accuracy_meters': 101}, 'routing_location_inaccurate'),
    ({'travel_mode': 'transit', 'city': None}, 'routing_city_required'),
])
def test_unusable_current_location_never_calls_map(changes, code):
    changes = dict(changes)
    if isinstance(changes.get('origin_observed_at'), timedelta):
        changes['origin_observed_at'] = datetime.now(UTC) + changes['origin_observed_at']
    async def unexpected(_):
        raise AssertionError('Map must not be called')
    with pytest.raises(RoutingProviderError) as error:
        asyncio.run(AMapRoutingProvider(AMapContentProvider('test', unexpected)).route(request(**changes)))
    assert error.value.code == code


def test_transit_city_and_provider_failure_remain_explicit():
    class Provider:
        async def route(self, query):
            assert query.mode == 'transit' and query.city == '杭州市'
            raise MapProviderError('配额耗尽', code='map_quota_exceeded')
    with pytest.raises(RoutingProviderError) as error:
        asyncio.run(AMapRoutingProvider(Provider()).route(request(travel_mode='transit')))
    assert error.value.code == 'map_quota_exceeded'


def test_stale_route_is_not_promoted_to_current_navigation():
    class Provider:
        async def route(self, query):
            now = datetime.now(UTC)
            return RouteResult(origin=query.origin, destination=query.destination, mode=query.mode,
                distance_meters=100, duration_seconds=100, path=[query.origin, query.destination],
                source=Source(source_url='https://lbs.amap.com', fetched_at=now-timedelta(minutes=10), expires_at=now-timedelta(minutes=5)))
    with pytest.raises(RoutingProviderError) as error:
        asyncio.run(AMapRoutingProvider(Provider()).route(request()))
    assert error.value.code == 'routing_result_stale'
