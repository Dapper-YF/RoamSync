import io
import asyncio
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from urllib.error import HTTPError

import pytest

from app import maps_service


def test_map_read_retries_one_transient_timeout(monkeypatch):
    calls = []

    def respond(url, *, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise TimeoutError()
        return io.BytesIO(b'{"status":"1"}')

    monkeypatch.setattr(maps_service, "urlopen", respond)
    assert maps_service._get_json("https://restapi.amap.com/test")["status"] == "1"
    assert len(calls) == 2


def test_map_quota_response_is_not_retried(monkeypatch):
    calls = []

    def reject(url, *, timeout):
        calls.append(url)
        raise HTTPError(url, 429, "quota", {}, None)

    monkeypatch.setattr(maps_service, "urlopen", reject)
    with pytest.raises(maps_service.MapProviderError):
        maps_service._get_json("https://restapi.amap.com/test")
    assert len(calls) == 1


def test_map_qps_limit_backs_off_once_and_recovers(monkeypatch):
    from unittest.mock import Mock
    calls = Mock(side_effect=[io.BytesIO(b'{"status":"0","info":"CUQPS_HAS_EXCEEDED_THE_LIMIT"}'), io.BytesIO(b'{"status":"1"}')])
    sleep = Mock()
    monkeypatch.setattr(maps_service, "urlopen", calls)
    monkeypatch.setattr(maps_service.clock_time, "sleep", sleep)
    assert maps_service._get_json("https://restapi.amap.com/test")["status"] == "1"
    assert calls.call_count == 2
    sleep.assert_called_once_with(1.1)


def test_map_qps_limit_exhaustion_has_a_specific_error():
    error = maps_service._provider_response_error({"status": "0", "info": "CUQPS_HAS_EXCEEDED_THE_LIMIT"}, "失败")
    assert error.code == "map_rate_limited" and error.status_code == 429


def test_cached_estimate_requires_explicit_estimate_permission():
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace
    now = datetime.now(UTC)
    cached = SimpleNamespace(expires_at=now + timedelta(hours=1), is_estimated=True, path=[])
    assert not maps_service.usable_route_cache(cached, now,
        SimpleNamespace(amap_rest_key="", allow_map_estimates=False))
    assert maps_service.usable_route_cache(cached, now,
        SimpleNamespace(amap_rest_key="", allow_map_estimates=True))
    assert not maps_service.usable_route_cache(cached, now,
        SimpleNamespace(amap_rest_key="real-key", allow_map_estimates=True))


def transit_route_payload():
    return {"status": "1", "route": {"transits": [{"distance": "5000", "duration": "1801",
        "segments": [{"walking": {"duration": "120", "steps": [{"polyline": "104.13,30.74;104.12,30.73"}]},
            "bus": {"buslines": [{"name": "测试地铁", "polyline": "104.12,30.73;104.06,30.65"}]}}]}]}}


@pytest.mark.parametrize("city,district_calls", [("成都市", 1), ("510100", 0), ("028", 0)])
def test_planning_transit_uses_shared_exact_city_resolution_and_actual_geometry(monkeypatch, city, district_calls):
    calls = []
    def request(url):
        parsed = urlparse(url); params = parse_qs(parsed.query); calls.append((parsed.path, params))
        if parsed.path == "/v3/config/district":
            assert params["keywords"] == ["成都市"]
            return {"status": "1", "districts": [{"name": "成都市", "level": "city", "adcode": "510100", "citycode": "028"}]}
        assert parsed.path == "/v5/direction/transit/integrated"
        assert params["city1"] == params["city2"] == ["510100" if city == "成都市" else city]
        assert params["origin"] == ["104.138176,30.740573"]
        assert params["destination"] == ["104.063749,30.657297"]
        return transit_route_payload()
    monkeypatch.setattr(maps_service, "get_settings", lambda: SimpleNamespace(amap_rest_key="fixture-key"))
    monkeypatch.setattr(maps_service, "_get_json", request)
    origin = SimpleNamespace(longitude=104.138176, latitude=30.740573)
    destination = SimpleNamespace(longitude=104.063749, latitude=30.657297)
    result = asyncio.run(maps_service._fetch_amap_route(origin, destination, "transit", city))
    assert result == (5000, 31, "AMap Route 2.0", False,
        [[104.13, 30.74], [104.12, 30.73], [104.06, 30.65]], [])
    assert len(calls) == district_calls + 1


@pytest.mark.parametrize("city,payload,error,call_count", [
    ("", {}, "map_city_required", 0),
    ("成都", {"status": "1", "districts": []}, "map_city_unresolved", 1),
    ("成都", {"status": "1", "districts": [{"name": "成都市", "level": "city", "adcode": "510100"}]*2}, "map_city_ambiguous", 1),
])
def test_planning_transit_city_failure_never_sends_an_invalid_route_request(monkeypatch, city, payload, error, call_count):
    calls = []
    def request(url):
        calls.append(urlparse(url).path)
        assert calls[-1] == "/v3/config/district"
        return payload
    monkeypatch.setattr(maps_service, "get_settings", lambda: SimpleNamespace(amap_rest_key="fixture-key"))
    monkeypatch.setattr(maps_service, "_get_json", request)
    point = SimpleNamespace(longitude=104.06, latitude=30.65)
    with pytest.raises(maps_service.MapProviderError) as caught:
        asyncio.run(maps_service._fetch_amap_route(point, point, "transit", city))
    assert caught.value.code == error and len(calls) == call_count


@pytest.mark.parametrize("invalid", ["no_transit", "no_geometry", "provider_rejected"])
def test_planning_transit_invalid_evidence_never_becomes_an_estimated_success(monkeypatch, invalid):
    payload = transit_route_payload()
    if invalid == "no_transit": payload["route"]["transits"][0]["segments"][0].pop("bus")
    if invalid == "no_geometry":
        segment = payload["route"]["transits"][0]["segments"][0]
        segment["walking"]["steps"] = []
        segment["bus"]["buslines"][0].pop("polyline")
    if invalid == "provider_rejected": payload = {"status": "0", "info": "INVALID_PARAMS", "infocode": "20000"}
    monkeypatch.setattr(maps_service, "get_settings", lambda: SimpleNamespace(amap_rest_key="fixture-key", allow_map_estimates=False))
    monkeypatch.setattr(maps_service, "_get_json", lambda url: payload)
    point = SimpleNamespace(longitude=104.06, latitude=30.65)
    with pytest.raises(maps_service.MapProviderError):
        asyncio.run(maps_service.fetch_route_evidence(point, point, "transit", "510100"))
