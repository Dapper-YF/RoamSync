import asyncio
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.pool import StaticPool

from app.map_transport import MapProviderError
from app.place_content.contracts import GeoPoint, RouteQuery, SearchQuery
from app.place_content.provider import AMapContentProvider, normalize_poi, stable_place_id
from app.place_content.repository import ContentRepository, favorites, metadata
from app.place_content.routes import create_router
from app.place_content.service import PlaceContentService


POI = {"id": "B000TEST01", "name": "测试餐厅", "location": "120.15,30.25", "cityname": "杭州市", "typecode": "050100", "address": "测试路1号", "biz_ext": {"rating": [], "cost": "88"}, "photos": [{"url": "https://example.com/photo.jpg"}]}


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def system():
    calls = []
    state = {"failure": None, "pois": [POI]}

    async def request(url):
        calls.append(url)
        if state["failure"]:
            raise state["failure"]
        if "/config/district?" in url:
            keyword = parse_qs(urlparse(url).query)["keywords"][0]
            if "district_payload" in state:
                return state["district_payload"]
            cities = {"杭州": ("杭州市", "330100", "0571"), "杭州市": ("杭州市", "330100", "0571"), "绍兴市": ("绍兴市", "330600", "0575"), "成都": ("成都市", "510100", "028"), "成都市": ("成都市", "510100", "028")}
            row = cities.get(keyword)
            return {"status": "1", "districts": [{"name": row[0], "level": "city", "adcode": row[1], "citycode": row[2]}] if row else []}
        if "/direction/" in url:
            if "route_payload" in state:
                return state["route_payload"]
            return {"status": "1", "route": {"paths": [{"distance": "1234", "cost": {"duration": "567"}, "steps": [{"polyline": "120.15,30.25;120.16,30.26"}]}]}}
        return {"status": "1", "count": str(len(state["pois"])), "pois": state["pois"]}

    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    metadata.create_all(engine)
    repository = ContentRepository(engine)
    service = PlaceContentService(AMapContentProvider("fixture-only", request), repository)

    def owner(authorization: str | None = Header(default=None)):
        if authorization not in ("Bearer alice", "Bearer bob"):
            raise HTTPException(401)
        return authorization.removeprefix("Bearer ")

    app = FastAPI()
    app.include_router(create_router(service, owner))
    with TestClient(app) as client:
        yield client, service, repository, calls, state
    engine.dispose()


@pytest.mark.parametrize("rating", [None, "", [], {}, "NaN", "Infinity", "-1", "0", "6", "bad"])
def test_unknown_rating_never_becomes_zero(rating):
    place = normalize_poi({**POI, "biz_ext": {"rating": rating}})
    assert place.rating is None and place.rating_status == "unknown"


def test_provider_facts_do_not_invent_quotes_or_images():
    food = normalize_poi(POI)
    assert food.price.amount == 88 and food.price.unit == "per_person_reference"
    assert food.price.verified_live_quote is False
    assert food.images == [] and food.image_status == "withheld_pending_license"
    hotel = normalize_poi({**POI, "typecode": "100100", "biz_ext": {"cost": "999", "rating": "4.5"}})
    assert hotel.price is None and hotel.rating == 4.5
    assert hotel.source.provider_updated_at is None


def test_stable_provider_identity_is_not_name_based():
    a = normalize_poi(POI)
    b = normalize_poi({**POI, "name": "改名"})
    c = normalize_poi({**POI, "id": "B000OTHER"})
    assert a.ref == b.ref and a.ref.place_id != c.ref.place_id


def test_provider_alias_is_metadata_and_never_changes_place_identity():
    canonical = normalize_poi({**POI, "id": "B000ALIAS", "name": "正式名称", "alias": "旧称;提供商原文"})
    renamed = normalize_poi({**POI, "id": "B000ALIAS", "name": "更新名称", "alias": ["旧称;提供商原文", "  另一个称呼  "]})
    same_alias_other_place = normalize_poi({**POI, "id": "B000OTHER", "name": "另一地点", "alias": "旧称;提供商原文"})

    assert canonical.aliases == ["旧称;提供商原文"]  # provider punctuation is preserved intact
    assert renamed.aliases == ["旧称;提供商原文", "另一个称呼"]
    assert canonical.ref.place_id == renamed.ref.place_id
    assert canonical.ref.place_id != same_alias_other_place.ref.place_id


def test_complete_no_trip_api_flow(system):
    client, service, repo, calls, state = system
    result = client.get("/api/v1/places/search", params={"city": "杭州", "category": "food"})
    assert result.status_code == 200
    place = result.json()["items"][0]
    pid = place["ref"]["place_id"]
    assert place["rating"] is None and place["location"]["coordinate_system"] == "GCJ02"
    assert client.get(f"/api/v1/places/{pid}").json()["ref"]["place_id"] == pid
    headers = {"Authorization": "Bearer alice"}
    for _ in range(2):
        assert client.put(f"/api/v1/me/favorites/{pid}?owner_id=bob", headers=headers).status_code == 200
    assert client.get("/api/v1/me/favorites", headers=headers).json()[0]["place"]["ref"]["place_id"] == pid
    assert client.get("/api/v1/me/favorites", headers={"Authorization": "Bearer bob"}).json() == []
    assert client.get(f"/api/v1/me/favorites/{pid}", headers=headers).json()["is_favorite"] is True
    assert client.put(f"/api/v1/me/favorites/{pid}").status_code == 401
    with repo.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(favorites)) == 1
    route = client.post("/api/v1/routes/query", json={"origin": place["location"], "destination": {"longitude": 120.16, "latitude": 30.26}, "mode": "walk"})
    assert route.status_code == 200 and route.json()["duration_seconds"] == 567
    assert route.json()["navigation_available"] is False
    for _ in range(2):
        assert client.delete(f"/api/v1/me/favorites/{pid}", headers=headers).status_code == 204
    assert client.get("/api/v1/me/favorites", headers=headers).json() == []
    assert set(inspect(repo.engine).get_table_names()) == {"v2_content_places", "v2_content_favorites"}


def test_search_filters_and_nearby(system):
    client, _, _, calls, _ = system
    for category, code in [("food", "050000"), ("lodging", "100000"), ("attraction", "110000")]:
        assert client.get("/api/v1/places/search", params={"city": "杭州", "category": category}).status_code == 200
        assert parse_qs(urlparse(calls[-1]).query)["types"] == [code]
    assert client.get("/api/v1/places/search", params={"query": "西湖", "longitude": 120.1, "latitude": 30.2, "radius_meters": 2000}).status_code == 200
    assert "/place/around?" in calls[-1]
    assert parse_qs(urlparse(calls[-1]).query)["radius"] == ["2000"]


@pytest.mark.parametrize("params", [{}, {"query": "西湖"}, {"city": "杭州"}, {"city": "杭州", "category": "bogus"}, {"query": "西湖", "longitude": 120}, {"city": "杭州", "query": "西湖", "coordinate_system": "WGS84"}, {"query": "西湖", "longitude": "nan", "latitude": 30}])
def test_invalid_search_is_explicit(system, params):
    client, _, _, calls, _ = system
    assert client.get("/api/v1/places/search", params=params).status_code == 422
    assert not calls


def test_empty_failure_and_identity_downgrade(system):
    client, service, repo, calls, state = system
    pid = client.get("/api/v1/places/search?city=杭州&query=餐厅").json()["items"][0]["ref"]["place_id"]
    state["pois"] = []
    assert client.get("/api/v1/places/search?city=杭州&query=不存在").json()["status"] == "empty"
    missing = client.get(f"/api/v1/places/{pid}").json()
    assert missing["identity_status"] == "provider_id_invalid" and missing["source"]["freshness"] == "stale"
    headers = {"Authorization": "Bearer alice"}
    client.put(f"/api/v1/me/favorites/{pid}", headers=headers)
    saved = client.get("/api/v1/me/favorites", headers=headers).json()[0]["place"]
    assert saved["identity_status"] == "provider_id_invalid" and saved["source"]["freshness"] == "stale"
    from uuid import UUID
    with pytest.raises(MapProviderError) as invalid:
        run(service.get_place(UUID(pid), allow_stale=False))
    assert invalid.value.status_code == 410
    state["failure"] = MapProviderError("secret-url", code="map_quota_exceeded", status_code=429)
    assert client.get("/api/v1/places/search?city=杭州&query=餐厅").status_code == 429
    cached = client.get(f"/api/v1/places/{pid}")
    assert cached.json()["identity_status"] == "provider_unavailable" and "secret-url" not in cached.text
    with pytest.raises(MapProviderError):
        run(service.get_place(UUID(pid), allow_stale=False))
    assert client.get(f"/api/v1/places/{uuid4()}").status_code == 404


@pytest.mark.parametrize("payload", [[], {"status": "1", "pois": {}}, {"status": "1", "pois": [{"id": "X", "name": "坏坐标", "location": "nan,nan"}]}])
def test_malformed_provider_data_is_not_a_successful_empty(payload):
    async def request(url):
        return payload
    with pytest.raises(MapProviderError) as error:
        run(AMapContentProvider("fixture-only", request).search(SearchQuery(query="景点", city="杭州")))
    assert error.value.code == "map_invalid_response"


def test_wrong_detail_identity_is_not_silently_rebound(system):
    client, _, _, _, state = system
    pid = client.get("/api/v1/places/search?city=杭州&query=餐厅").json()["items"][0]["ref"]["place_id"]
    state["pois"] = [{**POI, "id": "DIFFERENT"}]
    result = client.get(f"/api/v1/places/{pid}").json()
    assert result["ref"]["place_id"] == pid and result["identity_status"] == "uncertain"


def test_stale_favorite_projection(system):
    client, _, repo, _, _ = system
    place = normalize_poi(POI, fetched_at=datetime.now(UTC) - timedelta(days=1))
    repo.save(place)
    repo.favorite("alice", place.ref.place_id)
    saved = client.get("/api/v1/me/favorites", headers={"Authorization": "Bearer alice"}).json()[0]["place"]
    assert saved["source"]["freshness"] == "stale"


def test_missing_key_never_returns_fake_empty():
    with pytest.raises(MapProviderError, match="Key"):
        run(AMapContentProvider("").search(SearchQuery(query="西湖", city="杭州")))


@pytest.mark.parametrize("patch", [{"mode": "transit"}, {"origin": {"longitude": 120, "latitude": 30, "coordinate_system": "WGS84"}}, {"origin": {"longitude": 181, "latitude": 30}}])
def test_route_rejects_unsupported_modes_and_crs(system, patch):
    client, _, _, calls, _ = system
    payload = {"origin": {"longitude": 120, "latitude": 30}, "destination": {"longitude": 121, "latitude": 31}, **patch}
    assert client.post("/api/v1/routes/query", json=payload).status_code == 422
    assert calls == []


def test_persistence_survives_repository_restart(tmp_path):
    url = f"sqlite:///{tmp_path / 'isolated.db'}"
    engine = create_engine(url)
    metadata.create_all(engine)
    repo = ContentRepository(engine)
    place = normalize_poi({**POI, "alias": ["测试别名"]})
    repo.save(place)
    repo.favorite("alice", place.ref.place_id)
    saved_at = repo.list_favorites("alice")[0].saved_at
    engine.dispose()
    engine = create_engine(url)
    restarted = ContentRepository(engine)
    restarted.favorite("alice", place.ref.place_id)
    assert restarted.get(place.ref.place_id).ref == place.ref
    assert restarted.get(place.ref.place_id).aliases == ["测试别名"]
    assert restarted.list_favorites("alice")[0].saved_at == saved_at
    engine.dispose()


def test_owner_boundary_fails_closed(system):
    _, service, _, _, _ = system
    app = FastAPI()
    app.include_router(create_router(service))
    with TestClient(app) as client:
        assert client.get("/api/v1/me/favorites?owner_id=alice").status_code == 503


def test_empty_server_owner_fails_closed(system):
    _, service, _, _, _ = system
    app = FastAPI()
    app.include_router(create_router(service, lambda: " "))
    with TestClient(app) as client:
        assert client.get("/api/v1/me/favorites?owner_id=alice").status_code == 503


def test_versioned_golden_fixture_matches_dtos():
    import json
    from pathlib import Path
    from app.place_content.contracts import Favorite, FavoriteState, Place, RouteResult, SearchResponse
    fixture = json.loads((Path(__file__).parent / "fixtures/place_content_v1.json").read_text(encoding="utf-8"))
    assert fixture["version"] == "place-content-v1" and fixture["synthetic"] is True
    SearchResponse.model_validate(fixture["search_response"])
    SearchResponse.model_validate(fixture["empty_search"])
    legacy_place = Place.model_validate(fixture["lodging_detail"])
    assert legacy_place.aliases == []  # older place responses remain valid
    assert legacy_place.model_dump(mode="json")["aliases"] == []
    Place.model_validate(fixture["stale_detail"])
    FavoriteState.model_validate(fixture["favorite_state"])
    Favorite.model_validate(fixture["favorites"][0])
    RouteQuery.model_validate(fixture["route_request"])
    RouteResult.model_validate(fixture["route_response"])


def transit_payload():
    # Synthetic AMap v5 shape: nested walking and busline geometry, never live data.
    return {"status":"1", "route":{"transits":[{"distance":"5000", "cost":{"duration":"1800"}, "segments":[
        {"walking":{"cost":{"duration":"120"},"steps":[{"polyline":{"polyline":"120.15,30.25;120.151,30.251"}}]},
         "bus":{"buslines":[{"name":"地铁1号线(测试方向)", "departure_stop":{"name":"测试起站"},"arrival_stop":{"name":"测试终站"},"polyline":"120.151,30.251;120.16,30.26"}]}},
        {"walking":{"duration":"60","steps":[{"polyline":"120.16,30.26;120.161,30.261"}]}}
    ]}]}}


def test_real_transit_shape_is_parsed_and_read_receipt_retains_transfer_evidence(system, monkeypatch):
    import app.maps_service as maps
    def no_estimate(*args, **kwargs):
        pytest.fail("content provider must never enter estimate fallback")
    monkeypatch.setattr(maps, "_estimated_route", no_estimate)
    client, service, _, calls, state = system
    state["route_payload"] = transit_payload()
    result = client.post("/api/v1/routes/query", json={"origin":{"longitude":120.15,"latitude":30.25},"destination":{"longitude":120.161,"latitude":30.261},"mode":"transit","city":" 杭州市 ","destination_city":"绍兴市"})
    assert result.status_code == 200, result.text
    value = result.json()
    assert value["mode"] == "transit" and value["distance_meters"] == 5000 and value["duration_seconds"] == 1800
    assert value["walking_duration_seconds"] == 180
    assert value["transit_steps"] == ["步行约2分钟", "地铁1号线(测试方向)：测试起站 → 测试终站", "步行约1分钟"]
    assert len(value["path"]) == 4 and value["is_estimated_fallback"] is False
    assert "/v5/direction/transit/integrated?" in calls[-1]
    assert parse_qs(urlparse(calls[-1]).query)["city1"] == ["330100"]
    assert parse_qs(urlparse(calls[-1]).query)["city2"] == ["330600"]
    assert [parse_qs(urlparse(url).query)["keywords"][0] for url in calls if "/config/district?" in url] == ["杭州市", "绍兴市"]
    receipt = service.read_route(value["reference_id"])
    assert receipt["transit_steps"] == value["transit_steps"] and "path" not in receipt


def test_dated_transit_uses_the_planned_shanghai_departure_instead_of_now(system):
    client, _, _, calls, state = system
    state['route_payload'] = transit_payload()
    payload={'origin':{'longitude':120.15,'latitude':30.25},'destination':{'longitude':120.161,'latitude':30.261},
        'mode':'transit','city':'杭州市','departure_at':'2026-11-21T05:00:00+00:00'}
    result=client.post('/api/v1/routes/query',json=payload)
    assert result.status_code==200, result.text
    params=parse_qs(urlparse(calls[-1]).query)
    assert params['date']==['2026-11-21'] and params['time']==['13-00']
    count=len(calls)
    payload['departure_at']='2026-11-21T13:00:00'
    assert client.post('/api/v1/routes/query',json=payload).status_code==422
    assert len(calls)==count


@pytest.mark.parametrize("city", [None, "", "   "])
def test_transit_missing_city_never_calls_provider(system, city):
    client, _, _, calls, _ = system
    result = client.post("/api/v1/routes/query", json={"origin":{"longitude":120,"latitude":30},"destination":{"longitude":121,"latitude":31},"mode":"transit","city":city})
    assert result.status_code == 422 and calls == []


def test_transit_empty_and_malformed_routes_never_become_estimated_success(system, monkeypatch):
    import app.maps_service as maps
    monkeypatch.setattr(maps, "_estimated_route", lambda *args: pytest.fail("estimate fallback called"))
    client, _, _, _, state = system
    query = {"origin":{"longitude":120,"latitude":30},"destination":{"longitude":121,"latitude":31},"mode":"transit","city":"杭州"}
    state["route_payload"] = {"status":"1","route":{"transits":[]}}
    assert client.post("/api/v1/routes/query",json=query).status_code == 404
    state["route_payload"] = transit_payload()
    state["route_payload"]["route"]["transits"][0]["segments"] = [{"walking":{"duration":"1800","steps":[{"polyline":"120,30;121,31"}]}}]
    assert client.post("/api/v1/routes/query",json=query).status_code == 503  # walking-only cannot masquerade as transit
    state["failure"] = MapProviderError("provider failed", code="map_provider_unavailable")
    assert client.post("/api/v1/routes/query",json=query).status_code == 503


def test_transit_unknown_walking_duration_stays_unknown(system):
    client, _, _, _, state = system
    state["route_payload"] = transit_payload()
    state["route_payload"]["route"]["transits"][0]["segments"][0]["walking"].pop("cost")
    value = client.post("/api/v1/routes/query",json={"origin":{"longitude":120,"latitude":30},"destination":{"longitude":121,"latitude":31},"mode":"transit","city":"杭州"}).json()
    assert value["walking_duration_seconds"] is None
    assert value["duration_seconds"] == 1800 and value["is_estimated_fallback"] is False


def test_transit_reuses_route_distance_and_known_walking_step_costs(system):
    client, _, _, _, state = system
    state["route_payload"] = transit_payload()
    route = state["route_payload"]["route"]
    route["distance"] = route["transits"][0].pop("distance")
    walk = route["transits"][0]["segments"][0]["walking"]
    walk.pop("cost")
    walk["steps"][0]["cost"] = {"duration":"120"}
    value = client.post("/api/v1/routes/query",json={"origin":{"longitude":120,"latitude":30},"destination":{"longitude":121,"latitude":31},"mode":"transit","city":"杭州"}).json()
    assert value["distance_meters"] == 5000 and value["walking_duration_seconds"] == 180


TRANSIT_QUERY = {"origin":{"longitude":104.053307,"latitude":30.663869},"destination":{"longitude":104.047992,"latitude":30.646168},"mode":"transit","city":"成都市"}


def test_chinese_transit_city_is_resolved_once_to_exact_provider_code_with_the_same_transport(system):
    client, _, _, calls, state = system
    state["route_payload"] = transit_payload()
    response = client.post("/api/v1/routes/query",json=TRANSIT_QUERY)
    assert response.status_code == 200, response.text
    assert len(calls) == 2
    district, route = [parse_qs(urlparse(url).query) for url in calls]
    assert "/v3/config/district?" in calls[0]
    assert district["keywords"] == ["成都市"] and district["subdistrict"] == ["0"]
    assert route["city1"] == route["city2"] == ["510100"]
    assert all(parse_qs(urlparse(url).query)["key"] == ["fixture-only"] for url in calls)
    assert response.json()["is_estimated_fallback"] is False


@pytest.mark.parametrize("code", ["510100", "028", "0571"])
def test_explicit_numeric_transit_city_code_passes_through_without_guessing(system,code):
    client, _, _, calls, state = system
    state["route_payload"] = transit_payload()
    response = client.post("/api/v1/routes/query",json={**TRANSIT_QUERY,"city":code})
    assert response.status_code == 200
    assert len(calls) == 1 and "/transit/integrated?" in calls[0]
    params = parse_qs(urlparse(calls[0]).query)
    assert params["city1"] == params["city2"] == [code]


@pytest.mark.parametrize("payload,code", [
    ({"status":"1","districts":[]},"map_city_unresolved"),
    ({"status":"1","districts":[{"name":"杭州市","level":"city","adcode":"330100","citycode":"0571"}]},"map_city_unresolved"),
    ({"status":"1","districts":[{"name":"成都市","level":"district","adcode":"510100","citycode":"028"}]},"map_city_unresolved"),
    ({"status":"1","districts":[{"name":"成都市","level":"province","adcode":"510100","citycode":"028"}]},"map_city_unresolved"),
    ({"status":"1","districts":[{"name":"成都市","level":"city","adcode":[],"citycode":[]}]},"map_city_unresolved"),
    ({"status":"1","districts":[{"name":"成都市","level":"city","adcode":"510100","citycode":"028"},{"name":"成都市","level":"city","adcode":"510200","citycode":"0813"}]},"map_city_ambiguous"),
])
def test_unknown_wrong_city_and_ambiguous_transit_city_fail_before_route_request(system,payload,code):
    client, _, _, calls, state = system
    state["district_payload"] = payload
    state["route_payload"] = transit_payload()
    response = client.post("/api/v1/routes/query",json=TRANSIT_QUERY)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code
    assert len(calls) == 1 and "/config/district?" in calls[0]


def test_unresolved_destination_city_cannot_silently_inherit_the_origin_code(system):
    client, _, _, calls, state = system
    state["route_payload"] = transit_payload()
    response = client.post("/api/v1/routes/query",json={**TRANSIT_QUERY,"destination_city":"未知城市"})
    assert response.status_code == 422 and response.json()["detail"]["code"] == "map_city_unresolved"
    assert len(calls) == 2 and all("/config/district?" in url for url in calls)
    assert [parse_qs(urlparse(url).query)["keywords"][0] for url in calls] == ["成都市", "未知城市"]


@pytest.mark.parametrize("code", ["12","12345","000","000000"])
def test_invalid_numeric_city_is_not_guessed_or_sent_to_route(system,code):
    client, _, _, calls, _ = system
    response = client.post("/api/v1/routes/query",json={**TRANSIT_QUERY,"city":code})
    assert response.status_code == 422 and calls == []


def test_exact_city_can_use_the_provider_citycode_when_adcode_is_unavailable(system):
    client, _, _, calls, state = system
    state["district_payload"] = {"status":"1","districts":[{"name":"成都市","level":"city","adcode":[],"citycode":["028"]}]}
    state["route_payload"] = transit_payload()
    assert client.post("/api/v1/routes/query",json=TRANSIT_QUERY).status_code == 200
    assert parse_qs(urlparse(calls[-1]).query)["city1"] == ["028"]


def test_municipality_matches_exact_name_and_requires_a_provider_city_code(system):
    client, _, _, calls, state = system
    state["district_payload"] = {"status":"1","districts":[{"name":"北京市","level":"province","adcode":"110000","citycode":"010"}]}
    state["route_payload"] = transit_payload()
    assert client.post("/api/v1/routes/query",json={**TRANSIT_QUERY,"city":"北京"}).status_code == 200
    assert parse_qs(urlparse(calls[-1]).query)["city1"] == ["110000"]
    calls.clear()
    state["district_payload"]["districts"][0]["citycode"] = []
    assert client.post("/api/v1/routes/query",json={**TRANSIT_QUERY,"city":"北京"}).status_code == 422
    assert len(calls) == 1 and "/config/district?" in calls[0]



def test_named_search_omits_provider_types_to_prevent_unrelated_city_category_results():
    calls = []
    matching = {**POI,"id":"REAL-NAMED","name":"宽窄巷子景区","cityname":"成都市","typecode":"110000"}
    unrelated = {**POI,"id":"OTHER-SCENIC","name":"锦里古街","cityname":"成都市","typecode":"110000"}
    hotel = {**POI,"id":"NAMED-HOTEL","name":"宽窄巷子酒店","cityname":"成都市","typecode":"100000"}
    async def request(url):
        calls.append(url)
        # Mirrors the retained live counterexample: combining types returned an
        # unrelated city attraction, while keyword-only lookup found the target.
        return {"status":"1","count":"30","pois":[unrelated] if "types=" in url else [matching,hotel]}
    result = run(AMapContentProvider("fixture-only",request).search(SearchQuery(city="成都市",query="宽窄巷子",category="attraction",page=2,page_size=2)))
    params = parse_qs(urlparse(calls[0]).query)
    assert params["keywords"] == ["宽窄巷子"] and "types" not in params
    assert params["city"] == ["成都市"] and params["citylimit"] == ["true"]
    assert params["page"] == ["2"] and params["offset"] == ["2"]
    assert [place.name for place in result.items] == ["宽窄巷子景区"]
    assert result.total == 30 and result.page == 2 and result.page_size == 2
    assert result.provider_returned_count == 2


def test_valid_keyword_page_with_other_categories_is_empty_without_reclassifying_provider_data():
    async def request(url):
        assert "types=" not in url
        return {"status":"1","count":"40","pois":[{**POI,"name":"宽窄巷子酒店","typecode":"100000"}]}
    result = run(AMapContentProvider("fixture-only",request).search(SearchQuery(city="成都",query="宽窄巷子",category="attraction")))
    assert result.items == [] and result.status == "empty" and result.total == 40
    assert result.provider_returned_count == 1


def test_invalid_keyword_provider_identity_is_not_hidden_as_an_empty_category_match():
    async def request(url):
        return {"status":"1","count":"1","pois":[{"name":"宽窄巷子","typecode":"100000","location":"bad"}]}
    with pytest.raises(MapProviderError) as error:
        run(AMapContentProvider("fixture-only",request).search(SearchQuery(city="成都",query="宽窄巷子",category="attraction")))
    assert error.value.code == "map_invalid_response"


def test_nearby_keyword_search_keeps_center_radius_and_local_category_boundary():
    calls = []
    async def request(url):
        calls.append(url)
        return {"status":"1","count":"2","pois":[POI,{**POI,"id":"SCENIC","typecode":"110000"}]}
    result = run(AMapContentProvider("fixture-only",request).search(SearchQuery(query="面馆",category="food",center={"longitude":120.15,"latitude":30.25},radius_meters=1000)))
    assert "/v3/place/around?" in calls[0] and "types=" not in calls[0]
    assert parse_qs(urlparse(calls[0]).query)["radius"] == ["1000"]
    assert [place.ref.external_ref.provider_place_id for place in result.items] == [POI["id"]]
