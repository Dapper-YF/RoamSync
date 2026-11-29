"""No network/DB: forecast boundaries, material dedup, scope and auto policy."""
import asyncio
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import importlib.util
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.proactive.policy import (automatic_blockers, fingerprint, forecast_condition,
    protected, scope_errors, zero_cost_reorder)
from app.proactive.routes import create_router, PolicyRequest, DecisionRequest
from app.proactive.service import (_record, check_weather, guard_revision, undo_update,
    prepare_update, accept_update, record_accepted_revision, automatic_receipts, scheduled_weather_places)
from app.proactive.models import TripUpdate
from app.companion_facts import CompanionFactAdapter
from app.travel_facts.models import FactRequirement, FactType, DestinationSubject, GeoPoint, TimeScope

NOW = datetime(2026, 10, 26, 1, tzinfo=UTC)
DAY = "2026-10-27"


def row(**changes):
    return {"id": "a", "date": DAY, "scheduled_time": "10:00:00", "status": "planned", "schedule_locked": False,
        "importance": "normal", "can_skip": True, "note": None, **changes}


def review():
    a = {"activity_id": "a", "place_id": "p", "name": "场馆", "date": DAY, "time": "10:00",
        "duration_minutes": 60, "estimated_cost_fen": 0, "locked": False}
    return {"complete": True, "changes": [{"kind": "change", "before": a, "after": {**a, "time": "14:00"}}]}


def proof():
    return {key: {"verified": True, "expires_at": (NOW + timedelta(minutes=1)).isoformat()} for key in ("cost", "opening", "constraints")}


@pytest.mark.parametrize("change", [{"schedule_locked": True}, {"status": "active"}, {"importance": "must_do"},
    {"can_skip": False}, {"note": "已预约10点"}, {"note": "booking confirmation"}, {"date": "2026-10-25"}])
def test_protected_activity_never_adjusted(change):
    item = row(**change)
    assert protected(item, item["date"], "Asia/Shanghai", NOW)


def test_started_or_navigation_target_is_protected():
    assert protected(row(), DAY, "Asia/Shanghai", NOW, ["a"])
    assert protected(row(), DAY, "Asia/Shanghai", datetime(2026, 10, 27, 2, tzinfo=UTC))


@pytest.mark.parametrize("mutation", ["day", "foreign", "new", "started", "incomplete"])
def test_scope_and_date_cannot_be_expanded(mutation):
    value = review()
    if mutation == "day": value["changes"][0]["after"]["date"] = "2026-10-28"
    if mutation == "foreign": value["changes"][0]["before"]["activity_id"] = "unrelated"
    if mutation == "new": value["changes"][0]["before"] = None
    if mutation == "started": value["changes"][0]["after"]["date"] = "2026-10-25"
    if mutation == "incomplete": value["complete"] = False
    assert scope_errors(value, [row()], {"a": row()}, "Asia/Shanghai", NOW)


def test_default_auto_denies_unverified_cost_hours_constraints():
    errors = automatic_blockers(review(), [row()], {"a": row()}, "Asia/Shanghai", NOW)
    assert any("费用" in item for item in errors) and any("开放时间" in item for item in errors)
    assert not automatic_blockers(review(), [row()], {"a": row()}, "Asia/Shanghai", NOW, verified=proof())
    expired = proof(); expired["opening"]["expires_at"] = NOW.isoformat()
    assert automatic_blockers(review(), [row()], {"a": row()}, "Asia/Shanghai", NOW, verified=expired)


def test_automatic_replacement_requires_explicitly_recognized_place():
    value = review(); value["changes"][0]["after"]["place_id"] = "unknown"
    assert any("明确认可" in text for text in automatic_blockers(value, [row()], {"a": row()}, "Asia/Shanghai", NOW, verified=proof()))


def test_pure_order_can_have_zero_incremental_cost_but_not_estimated_or_paid_routes():
    before = {"days": [{"date": DAY, "route_mode": "walk", "activities": [{"id": "a", "scheduled_time": "10:00"}, {"id": "b", "scheduled_time": "12:00"}]}]}
    proposed = {"route_legs": [{"mode": "walk", "provider": "amap", "is_estimated": False}]}
    assert zero_cost_reorder(review(), before, proposed)
    for route in ({"mode": "transit", "provider": "amap", "is_estimated": False}, {"mode": "walk", "provider": "amap", "is_estimated": True}):
        assert not zero_cost_reorder(review(), before, {"route_legs": [route]})
    changed = review(); changed["changes"][0]["after"]["estimated_cost_fen"] = 100
    assert not zero_cost_reorder(changed, before, proposed)
    shifted = review(); shifted["changes"][0]["after"]["time"] = "11:00"
    assert not zero_cost_reorder(shifted, before, proposed)


def weather_adapter(stale=False, probability=80):
    async def geocode(name):
        return {"results": [{"id": 1, "name": "南京", "admin1": "江苏省", "country_code": "CN", "feature_code": "PPLA", "timezone": "Asia/Shanghai", "latitude": 32.06, "longitude": 118.8}]}
    async def gateway(subject, scope, now):
        start = scope.start.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        return SimpleNamespace(provider="open_meteo", latitude=32.06, longitude=118.8,
            queried_at=(now - timedelta(hours=1) if stale else now).isoformat(), payload={"timezone": "UTC",
                "hourly_units": {"temperature_2m": "°C", "precipitation_probability": "%", "weather_code": "wmo code"},
                "hourly": {"time": [(start + timedelta(hours=i)).isoformat() for i in range(24)],
                    "temperature_2m": [20]*24, "precipitation_probability": [probability]*24, "weather_code": [3]*24}})
    return CompanionFactAdapter(geocoder=geocode, weather_gateway=gateway, clock=lambda: NOW)


@pytest.mark.parametrize("stale,probability,expected", [(False, 60, "elevated"), (False, 59, "low"), (True, 90, None)])
def test_existing_resolver_weather_threshold_and_expiry(stale, probability, expected):
    async def run():
        adapter = weather_adapter(stale, probability)
        plan = await adapter.plan_forecast("明天天气", "南京", [])
        values = await adapter.resolve_facts(plan.requirements[10:11])
        result = forecast_condition(values)
        assert (result["rain_risk"] if result else None) == expected
    asyncio.run(run())


@pytest.mark.parametrize("day,stale,expected", [(DAY, False, 1), (DAY, True, 0), ("2026-10-25", False, 0), ("2026-11-02", False, 0)])
def test_weather_binds_exact_future_activity_date_and_covered_hours(monkeypatch, day, stale, expected):
    import app.proactive.service as service
    import app.planning_context as planning_context
    async def run():
        item = row(date=day, place_id="p", name="公园", duration_minutes=60, day_id=str(uuid4()))
        monkeypatch.setattr(service, "current_rows", AsyncMock(return_value=([], {"a": item}, [])))
        context = {"trip": {"destination": "南京"}, "candidates": []}
        monkeypatch.setattr(planning_context, "build_planning_context", AsyncMock(return_value=SimpleNamespace(model_dump=lambda **kwargs: context)))
        monkeypatch.setattr(service, "scheduled_weather_places", AsyncMock(return_value={"p": {"id": "p", "name": "公园", "source": {"provider": "AMap POI"}, "tags": ["公园"]}}))
        record = AsyncMock(); monkeypatch.setattr(service, "_record", record)
        trip = SimpleNamespace(id=uuid4(), version=3, destination="南京", timezone="Asia/Shanghai", archived_at=None,
            start_date=date.fromisoformat(DAY), end_date=date.fromisoformat(DAY))
        monkeypatch.setattr("app.formal_write.lock_trip", AsyncMock(return_value=trip))
        await check_weather(AsyncMock(), trip, "owner", now=NOW, fact_adapter=weather_adapter(stale))
        assert record.await_count == expected
        if expected:
            evidence = record.call_args.args[5]
            assert evidence["date"] == day and evidence["facts"]
            assert "概率" in record.call_args.args[7] and "一定下雨" in record.call_args.args[7]
    asyncio.run(run())


@pytest.mark.parametrize("mismatch", [None, "source_url", "canonical", "provider_id", "snapshot_ref", "missing_snapshot", "missing_taxonomy"])
def test_promoted_weather_place_requires_exact_persisted_provider_identity(mismatch):
    from app.place_content.provider import normalize_poi
    from app.candidate_decisions import place_exposure
    from unittest.mock import MagicMock
    async def run():
        detail = normalize_poi({"id": "B_WEATHER_TEST", "name": "公园", "location": "104.06,30.67",
            "typecode": "110101", "type": "风景名胜;公园广场;公园"}, fetched_at=NOW)
        identity = detail.ref.place_id
        source = SimpleNamespace(id=uuid4(), provider="amap", url=detail.source.source_url)
        place = SimpleNamespace(id=uuid4(), name="公园", longitude=104.06, latitude=30.67,
            tags=[f"canonical_place:{identity}", "provider_place:amap:B_WEATHER_TEST", "公园"])
        snapshot = detail.model_dump(mode="json")
        if mismatch == "source_url": source.url = "https://www.amap.com/search?id=OTHER"
        if mismatch == "canonical": place.tags[0] = f"canonical_place:{uuid4()}"
        if mismatch == "provider_id": place.tags[1] = "provider_place:amap:OTHER"
        if mismatch == "snapshot_ref": snapshot["ref"]["external_ref"]["provider_place_id"] = "OTHER"
        if mismatch == "missing_snapshot": snapshot = None
        if mismatch == "missing_taxonomy": snapshot["provider_type"] = None
        session = AsyncMock()
        result = MagicMock(); result.all.return_value = [(place, source)]
        session.execute.return_value = result
        session.scalar.return_value = snapshot
        projection = await scheduled_weather_places(session, uuid4(), {"activity": {"place_id": str(place.id)}})
        exposure = place_exposure(projection[str(place.id)])
        assert exposure["hint"] == ("outdoor_visit" if mismatch is None else "unknown")
        # Taxonomy projection must not rewrite persisted source/identity tags.
        assert source.provider == "amap" and "公园" in place.tags
    asyncio.run(run())


@pytest.mark.parametrize("exposures", [["unknown"], ["unknown", "outdoor_visit"]])
def test_unknown_exposure_never_claims_whole_trip_has_no_weather_risk(monkeypatch, exposures):
    import app.proactive.service as service
    async def run():
        items = {str(i): row(id=str(i), place_id=str(i), name="公园", duration_minutes=60, day_id=str(uuid4())) for i in range(len(exposures))}
        monkeypatch.setattr(service, "current_rows", AsyncMock(return_value=([], items, [])))
        places = {str(i): {"id": str(i), "name": "公园", "source": {"provider": "AMap POI"},
            "tags": ["公园"] if exposure == "outdoor_visit" else []} for i,exposure in enumerate(exposures)}
        monkeypatch.setattr(service, "scheduled_weather_places", AsyncMock(return_value=places))
        monkeypatch.setattr("app.planning_context.build_planning_context", AsyncMock(return_value=SimpleNamespace(model_dump=lambda **kwargs: {"trip": {"destination": "南京"}, "candidates": []})))
        trip = SimpleNamespace(id=uuid4(), version=3, destination="南京", timezone="Asia/Shanghai", archived_at=None,
            start_date=date.fromisoformat(DAY), end_date=date.fromisoformat(DAY))
        monkeypatch.setattr("app.formal_write.lock_trip", AsyncMock(return_value=trip))
        record = AsyncMock(); monkeypatch.setattr(service, "_record", record)
        status, message = await check_weather(AsyncMock(), trip, "owner", now=NOW, fact_adapter=weather_adapter(probability=0))
        assert status == "unavailable" and "户外分类尚未核实" in message
        record.assert_not_awaited()
    asyncio.run(run())


def test_rejected_same_condition_does_not_repeat_even_with_new_evidence_ids():
    async def run():
        conditions = {"date": DAY, "rain_bands": ["elevated"]}
        old = SimpleNamespace(status="dismissed", evidence={"id": "old"})
        session = AsyncMock(); session.scalar.return_value = old
        trip = SimpleNamespace(id=uuid4(), version=2)
        result = await _record(session, trip, "owner", "weather", conditions, {"id": "refreshed"}, [], "reason")
        assert result is old and old.evidence == {"id": "old"}
        session.flush.assert_not_called()
        assert fingerprint(2, "weather", conditions) != fingerprint(3, "weather", conditions)
    asyncio.run(run())


def test_expired_weather_accept_fails_before_any_writer():
    async def run():
        identity, trip_id, run_id = uuid4(), uuid4(), uuid4()
        update = SimpleNamespace(trip_id=trip_id, planning_run_id=run_id, status="ready", kind="weather", evidence={"expires_at": "2020-01-01T00:00:00+00:00"})
        trip = SimpleNamespace(version=3)
        session = AsyncMock(); session.get.side_effect = [update, trip]
        with pytest.raises(ValueError, match="过期"):
            await guard_revision(session, SimpleNamespace(id=run_id, trip_id=trip_id, trigger_type="proactive_weather", trigger_snapshot={"proactive_update_id": str(identity)}, base_trip_version=3), SimpleNamespace())
        session.commit.assert_not_called()
    asyncio.run(run())


def test_undo_refuses_later_user_version_before_provider_or_write():
    async def run():
        session = AsyncMock(); session.get.return_value = SimpleNamespace(version=9)
        with pytest.raises(ValueError, match="后续修改"):
            await undo_update(session, SimpleNamespace(trip_id=uuid4(), status="accepted", accepted_trip_version=8), 9)
        session.commit.assert_not_called()
    asyncio.run(run())


def test_preview_cannot_revive_a_suggestion_dismissed_while_waiting_for_lock(monkeypatch):
    async def run():
        trip = SimpleNamespace(id=uuid4(), version=3)
        row = SimpleNamespace(id=uuid4(), trip_id=trip.id, base_trip_version=3, status="suggested", kind="preferences", planning_run_id=None)
        session = AsyncMock(); session.get.return_value = trip
        dismissed = SimpleNamespace(**{**vars(row), "status":"dismissed"})
        session.scalar.return_value = dismissed
        monkeypatch.setattr("app.formal_write.lock_trip", AsyncMock(return_value=trip))
        create = AsyncMock(); monkeypatch.setattr("app.proactive.service.create_planning_run", create)
        with pytest.raises(ValueError, match="状态已变化"):
            await prepare_update(session, row)
        create.assert_not_called()
        session.commit.assert_not_called()
    asyncio.run(run())


def test_automatic_receipts_for_an_older_revision_cannot_authorize_new_preview(monkeypatch):
    async def run():
        trip = SimpleNamespace(id=uuid4(), version=3, timezone="Asia/Shanghai")
        update = SimpleNamespace(id=uuid4(), trip_id=trip.id, base_trip_version=3, planning_run_id=uuid4(), affected=[row()], status="planning", auto_blockers=[])
        revision = SimpleNamespace(id=uuid4(), status="pending")
        state = SimpleNamespace(policy="low_risk_auto", authorized_at=NOW)
        session = AsyncMock(); session.scalar.side_effect = [update,revision,state]
        session.get.return_value = SimpleNamespace(id=update.planning_run_id)
        session.scalars.return_value = SimpleNamespace(all=lambda: [])
        monkeypatch.setattr("app.formal_write.lock_trip", AsyncMock(return_value=trip))
        monkeypatch.setattr("app.proactive.service.guard_revision", AsyncMock())
        monkeypatch.setattr("app.proactive.service.current_rows", AsyncMock(return_value=([],{"a":row()},[])))
        monkeypatch.setattr("app.proactive.service.revision_presentation_hash", lambda revision: "new")
        monkeypatch.setattr("app.proactive.service.revision_review", lambda revision: review())
        writer = AsyncMock(); monkeypatch.setattr("app.plan_revision_service.accept_plan_revision",writer)
        receipts = {**proof(), "_binding":{"revision_id":str(revision.id),"presentation_hash":"old","trip_version":3}}
        assert not await accept_update(session, update, 3, "new", automatic=True, receipts=receipts)
        assert update.status == "ready" and any("开放时间" in text for text in update.auto_blockers)
        writer.assert_not_called()
    asyncio.run(run())


@pytest.mark.parametrize("expired", ["weather", "cost", "opening", "constraints"])
def test_final_accept_hook_rechecks_deadlines_after_slow_validation(expired):
    async def run():
        trip = SimpleNamespace(id=uuid4(), version=2)
        run = SimpleNamespace(id=uuid4(), trip_id=trip.id, trigger_type="proactive_weather" if expired=="weather" else "proactive_preferences",
            trigger_snapshot={"proactive_update_id":str(uuid4())})
        now = datetime.now(UTC)
        receipts = {key:{"verified":True,"expires_at":(now+timedelta(seconds=20)).isoformat()} for key in ("cost","opening","constraints")}
        if expired != "weather": receipts[expired]["expires_at"] = (now-timedelta(seconds=1)).isoformat()
        update = SimpleNamespace(trip_id=trip.id, kind="weather" if expired=="weather" else "preferences", status="planning",
            evidence={"expires_at":(now-timedelta(seconds=1)).isoformat()},
            authorization={} if expired=="weather" else {"policy":"low_risk_auto","verification":receipts})
        session = AsyncMock(); session.scalar.return_value = update
        with pytest.raises(ValueError, match="过期"):
            await record_accepted_revision(session, run, SimpleNamespace(id=uuid4()), trip)
        assert update.status == "planning"
        session.commit.assert_not_called()
    asyncio.run(run())


def test_undo_does_not_depend_on_expired_original_weather_or_auto_receipts():
    async def run():
        trip = SimpleNamespace(id=uuid4(), version=3)
        run = SimpleNamespace(id=uuid4(), base_trip_version=2, trigger_type="proactive_undo", trigger_snapshot={"proactive_update_id":str(uuid4())})
        update = SimpleNamespace(trip_id=trip.id, kind="weather", status="accepted", evidence={"expires_at":"2020-01-01T00:00:00Z"},
            authorization={"policy":"low_risk_auto","verification":{}})
        session = AsyncMock(); session.scalar.return_value = update
        revision = SimpleNamespace(id=uuid4())
        await record_accepted_revision(session, run, revision, trip)
        assert update.status == "undone" and update.authorization["undo_revision_id"] == str(revision.id)
    asyncio.run(run())


def test_guard_rejects_raw_reserved_activity_edit_hidden_by_presentation_review(monkeypatch):
    import app.proactive.service as service
    async def run():
        trip_id, run_id, update_id, activity_id, place_id = (uuid4() for _ in range(5))
        future = (datetime.now(UTC)+timedelta(days=2)).date().isoformat()
        current = {"id":str(activity_id),"date":future,"place_id":str(place_id),"scheduled_time":"11:00:00",
            "duration_minutes":60,"estimated_cost_fen":0,"schedule_locked":True,"status":"planned","note":"用户已预约11点"}
        update = SimpleNamespace(trip_id=trip_id,planning_run_id=run_id,status="planning",kind="weather",
            evidence={"expires_at":(datetime.now(UTC)+timedelta(minutes=10)).isoformat()},affected=[{"id":str(uuid4()),"date":future}])
        trip = SimpleNamespace(id=trip_id,version=1,timezone="Asia/Shanghai")
        session = AsyncMock(); session.get.side_effect = [update,trip]
        monkeypatch.setattr(service,"current_rows",AsyncMock(return_value=([],{str(activity_id):current},[])))
        before = {"trip":{"version":1},"days":[{"date":future,"activities":[{**current,"name":"固定预约场馆"}]}],
            "candidates":[{"id":str(place_id),"name":"固定预约场馆"}],
            "execution_recovery":{"frozen_activity_ids":[],"protected_activity_ids":[]}}
        revision = SimpleNamespace(before_snapshot=before,validation_result={"valid":True,"warnings":[]},proposed_snapshot={"activities":[{"candidate_id":"reserved","day_date":future,
            "place_candidate_id":str(place_id),"planned_start_time":"13:00:00","duration_minutes":60,"estimated_cost_fen":0,
            "transport_mode_to_here":"walk","replaces_activity_id":str(activity_id),"locked":False}],"route_legs":[]})
        run = SimpleNamespace(id=run_id,trip_id=trip_id,base_trip_version=1,trigger_type="proactive_weather",trigger_snapshot={"proactive_update_id":str(update_id)})
        # Use the actual display projection: the attempted reserved-time edit
        # disappears there, so only the new raw-candidate guard can see it.
        from app.revision_presentation import revision_review
        shown = revision_review(revision)
        assert shown["complete"] and shown["changes"] == []
        with pytest.raises(ValueError,match="原始候选.*保护.*预约"):
            await guard_revision(session,run,revision)
        session.commit.assert_not_called()
    asyncio.run(run())


def test_short_opening_fact_response_is_not_automatic_success(monkeypatch):
    async def run():
        trip = SimpleNamespace(id=uuid4(), version=3, destination="南京", timezone="Asia/Shanghai")
        value = review(); place_id = str(uuid4()); value["changes"][0]["after"]["place_id"] = place_id
        revision = SimpleNamespace(id=uuid4(), before_snapshot={}, proposed_snapshot={"route_legs":[]}, validation_result={"valid":True})
        monkeypatch.setattr("app.proactive.service.revision_review", lambda revision:value)
        monkeypatch.setattr("app.proactive.service.revision_presentation_hash", lambda revision:"hash")
        monkeypatch.setattr("app.proactive.service.zero_cost_reorder", lambda *args:True)
        session = AsyncMock(); session.get.side_effect = [SimpleNamespace(source_record_id=uuid4(), name="南京博物院"),
            SimpleNamespace(provider="AMap POI",url="https://www.amap.com/search?id=B001907TGR")]
        adapter = SimpleNamespace(resolve_facts=AsyncMock(return_value=[]))
        receipts = await automatic_receipts(session, trip, revision, adapter=adapter)
        assert "cost" in receipts and "opening" not in receipts and "constraints" not in receipts
    asyncio.run(run())


@pytest.mark.parametrize('provider,city,valid', [('AMap POI','南京市',True),('amap','南京市',True),('amap','南京',False)])
def test_promoted_opening_identity_keeps_canonical_binding_and_normalizes_city(monkeypatch,provider,city,valid):
    from app.place_content.provider import stable_place_id
    async def run():
        trip = SimpleNamespace(id=uuid4(),version=3,destination=city,timezone='Asia/Shanghai')
        value = review(); value['changes'][0]['after']['place_id'] = str(uuid4())
        revision = SimpleNamespace(id=uuid4(),before_snapshot={},proposed_snapshot={'route_legs':[]},validation_result={'valid':True})
        monkeypatch.setattr('app.proactive.service.revision_review',lambda _:value)
        monkeypatch.setattr('app.proactive.service.revision_presentation_hash',lambda _:'hash')
        monkeypatch.setattr('app.proactive.service.zero_cost_reorder',lambda *args:True)
        tags = [f'canonical_place:{stable_place_id("B001907TGR")}', 'provider_place:amap:B001907TGR'] if valid else ['canonical_place:wrong','provider_place:amap:B001907TGR']
        session = AsyncMock(); session.get.side_effect = [SimpleNamespace(source_record_id=uuid4(),name='南京博物院',tags=tags),SimpleNamespace(provider=provider,url='https://www.amap.com/search?id=B001907TGR')]
        adapter = SimpleNamespace(resolve_facts=AsyncMock(return_value=[]))
        receipts = await automatic_receipts(session,trip,revision,adapter=adapter)
        if valid:
            requested = adapter.resolve_facts.call_args.args[0]
            assert requested[0].subject.ref == 'amap:B001907TGR'
            assert requested[0].subject.destination == '南京'
        else:
            adapter.resolve_facts.assert_not_called()
        assert 'opening' not in receipts
    asyncio.run(run())


@pytest.mark.parametrize("kind",["preferences","weather"])
def test_existing_run_dispatch_and_real_planner_prompt_receive_trigger_conditions(monkeypatch,kind):
    """Inspect the original dispatch and provider prompt, not only a snapshot."""
    from app.planning_graph_runtime import invoke_compiled_graph
    from app.openai_planner import build_planner_input
    from test_openai_planner import _state
    async def run():
        trip_id, update_id, activity_id, day_id = (uuid4() for _ in range(4))
        evidence={"date":DAY,"expires_at":(datetime.now(UTC)+timedelta(minutes=10)).isoformat()}
        if kind=="preferences":
            evidence["changes"]={"interests":{"before":["公园"],"after":["博物馆"]},"preferred_categories":{"before":["food"],"after":["attraction"]}}
        else:
            evidence["facts"]=[{"usable_as_current":True,"resolution_status":"resolved",
                "selected_fact":{"nature":"provider_prediction"},"selected_evidence":[{"provider":"open_meteo"}],
                "value":{"precipitation_probability_percent":80},"requirement":{"time_scope":{"start":DAY+"T10:00:00+08:00","end":DAY+"T11:00:00+08:00"}}}]
        update=SimpleNamespace(id=update_id,trip_id=trip_id,base_trip_version=1,status="suggested",kind=kind,evidence=evidence,
            affected=[{"id":str(activity_id),"day_id":str(day_id),"name":"博物馆","date":DAY,"scheduled_time":"10:00:00"}],
            planning_run_id=None,reason="发现影响，需要查看建议",fingerprint="f"*64)
        trip=SimpleNamespace(id=trip_id,version=1)
        db=AsyncMock();db.get.return_value=trip;db.scalar.side_effect=[update,None]
        monkeypatch.setattr("app.formal_write.lock_trip",AsyncMock(return_value=trip))
        async def create(session, trip, payload, **kwargs):
            return SimpleNamespace(id=uuid4(),trip_id=trip,user_request=payload.user_request,run_type=payload.run_type,
                entry_point=payload.entry_point,selected_day_id=payload.selected_day_id,selected_activity_id=payload.selected_activity_id,trigger_snapshot=kwargs["trigger_snapshot"])
        monkeypatch.setattr("app.proactive.service.create_planning_run",create)
        stored=await prepare_update(db,update)
        # This exact generated Run must survive the same detached resolver that
        # originally misread its prohibitions as remove_activity and demanded
        # nonexistent activities such as "城市" and "原活动引用".
        from app import planning_intent_service as intents
        from app.schemas import PlanningIntentParseRequest
        from datetime import date, time
        snapshot=intents.PlanningIntentSnapshot(
            trip=intents.PlanningTripFacts(trip_id,"南京",date.fromisoformat(DAY),date.fromisoformat(DAY),"Asia/Shanghai",1),
            days=(intents.PlanningDayFacts(day_id,date.fromisoformat(DAY),0),),
            activities=(intents._ActivityEntity(activity_id,day_id,date.fromisoformat(DAY),("博物馆",),
                category="culture",scheduled_time=time(10),duration_minutes=60),),
            candidates=(intents.PlanningCandidateFacts(uuid4(),"博物馆"),))
        resolution=await intents.resolve_planning_intent_snapshot(snapshot,PlanningIntentParseRequest(
            message=stored.user_request,entry_point=stored.entry_point,
            selected_day_id=stored.selected_day_id,selected_activity_id=stored.selected_activity_id),
            default_planning_intent="replan_trip")
        assert not resolution.requires_clarification, resolution.clarification_questions
        assert resolution.policy_decision.route == "plan_preview"
        assert "remove_activity" not in resolution.grounded_intent.operation_types
        assert resolution.grounded_intent.target_day_ids == [day_id]
        captured={}
        class OriginalProviderBoundary:
            async def ainvoke(self,graph_input,config):
                state,_,_=_state()
                state["user_request"]=graph_input["user_request"]
                prompt,_,_=build_planner_input(state,max_candidates=40)
                captured.update(prompt)
                return {}
        await invoke_compiled_graph(OriginalProviderBoundary(),stored)
        request=captured["user_request"]
        assert "不是本轮用户原话" in request and str(activity_id) in request
        if kind=="preferences":
            assert '"before":["公园"]' in request and '"after":["博物馆"]' in request
            assert '"before":["food"]' in request and '"after":["attraction"]' in request
            assert "新值优先于旧值" in request and "explicit_preferences_page" in request
        else:
            assert '"precipitation_probability_percent":80' in request and '"providers":["open_meteo"]' in request
            assert DAY+"T10:00:00+08:00" in request and DAY+"T11:00:00+08:00" in request
            assert "provider_prediction" in request and evidence["expires_at"] in request and "不代表一定下雨" in request
    asyncio.run(run())


def test_api_owner_is_dependency_and_body_cannot_supply_authority():
    app = FastAPI(); sessions = AsyncMock()
    app.include_router(create_router(sessions))
    with TestClient(app) as client:
        response = client.get(f"/api/v1/trips/{uuid4()}/updates")
        assert response.status_code == 503
    sessions.assert_not_called()
    with pytest.raises(ValueError):
        DecisionRequest(expected_trip_version=1, owner_id="attacker")
    with pytest.raises(ValueError):
        PolicyRequest(expected_trip_version=1, expected_policy_version=1, policy="all_changes")


def test_0039_migration_is_additive_and_preserves_existing_tables(monkeypatch):
    path = Path(__file__).parents[1] / "migrations/versions/20261026_0039_proactive_updates.py"
    spec = importlib.util.spec_from_file_location("proactive_migration", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    assert module.down_revision == "20261022_0038"
    tables = []; indexes = []
    monkeypatch.setattr(module.op, "create_table", lambda name, *args: tables.append(name))
    monkeypatch.setattr(module.op, "create_index", lambda name, table, columns: indexes.append(table))
    module.upgrade()
    assert set(tables) == {"proactive_trip_states", "trip_updates", "proactive_checks"}
    assert set(indexes) == set(tables)
