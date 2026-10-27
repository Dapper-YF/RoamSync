"""Isolated PostgreSQL: real Run -> Revision -> Validator -> Accept -> read.

Opening schedules and routes below are deterministic provider fixtures, not
evidence of a current live supplier response. No demo reset/production writes.
"""
import asyncio
from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.database import Base, Activity, DayPlan, PlaceCandidate, SourceRecord, Trip, TripPreferences, PlanningRun, PlanRevision
from app.proactive.models import ProactiveCheck, ProactiveTripState, TripUpdate
from app.proactive.service import (ensure_state, _record, current_rows, prepare_update, accept_update,
    undo_update, automatic_receipts, claim_check, run_check)
from app.planning_context import build_planning_context
from app.planning_run_repository import save_plan_revision
from app.plan_revision_service import validate_candidate_plan
from app.revision_presentation import revision_presentation_hash
from app.schemas import CandidateActivity, CandidatePlanSnapshot, CandidateRouteLeg


async def fixture_run(body):
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    trip_id, owner = uuid4(), "proactive-test-" + uuid4().hex
    target = datetime.now(UTC).date() + timedelta(days=2)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            from app.travel_preferences.service import metadata
            await conn.run_sync(metadata.create_all)
            from app.place_content.repository import metadata as content_metadata
            await conn.run_sync(content_metadata.create_all)
        async with sessions() as session:
            trip = Trip(id=trip_id, title="主动更新隔离回归", destination="南京", timezone="Asia/Shanghai", start_date=target, end_date=target,
                center_longitude=118.8, center_latitude=32.06)
            session.add(trip); await session.flush()
            day = DayPlan(trip_id=trip_id, date=target, label="当天", theme="博物馆与公园", position=0, route_mode="walk")
            session.add(day); session.add(TripPreferences(trip_id=trip_id, transport_modes=["walk"], daily_end_time=time(18)))
            await session.flush()
            activities = []
            for index, (name, poi, hour, category, tag) in enumerate([
                ("南京博物院", "B001907TGR", 10, "culture", "博物馆"), ("玄武湖公园", "B0019009MB", 12, "nature", "公园")]):
                source = SourceRecord(trip_id=trip_id, title=name, url="https://www.amap.com/search?id=" + poi,
                    provider="AMap POI", queried_at=datetime.now(UTC), confidence="high")
                session.add(source); await session.flush()
                place = PlaceCandidate(trip_id=trip_id, source_record_id=source.id, slug=f"place-{index}", name=name, category=category,
                    neighborhood="南京", description="隔离回归夹具", longitude=118.8 + index*.001, latitude=32.06,
                    suggested_duration_minutes=60, estimated_cost_fen=0, rating=4, tags=[tag])
                session.add(place); await session.flush()
                activity = Activity(day_plan_id=day.id, place_candidate_id=place.id, scheduled_time=time(hour), duration_minutes=60,
                    estimated_cost_fen=0, status="planned", position=index)
                session.add(activity); await session.flush(); activities.append((activity, place, source))
            await session.commit()
            await ensure_state(session, trip_id, owner)
            _, rows, _ = await current_rows(session, trip)
            affected = rows[str(activities[0][0].id)]; affected["name"] = "南京博物院"
            update = await _record(session, trip, owner, "weather", {"fixture_condition": "elevated"},
                {"date": target.isoformat(), "expires_at": (datetime.now(UTC)+timedelta(minutes=15)).isoformat()},
                [affected], "预报可能影响活动；本条为隔离供应商夹具")
            await session.commit()
            await body(sessions, trip_id, owner, target, day.id, activities, update.id)
    finally:
        async with sessions() as session:
            # Only this test's randomly identified Trip/owner can be removed.
            await session.execute(delete(Trip).where(Trip.id == trip_id))
            from app.travel_preferences.service import preferences
            await session.execute(delete(preferences).where(preferences.c.owner_id == owner))
            await session.commit()
        await engine.dispose()


def fixture_routes(snapshot):
    ordered = sorted(snapshot.activities, key=lambda item:(item.day_date,item.planned_start_time))
    legs = [CandidateRouteLeg(day_date=b.day_date, from_activity_ref=a.candidate_id, to_activity_ref=b.candidate_id, position=index,
        mode="walk", distance_meters=500, duration_minutes=10, provider="amap", is_estimated=False, path=[], calculated_at=datetime.now(UTC))
        for index,(a,b) in enumerate(zip(ordered,ordered[1:])) if a.day_date == b.day_date]
    return snapshot.model_copy(update={"route_legs": legs})


async def fixed_appointment(session, trip_id, day_id):
    """A distinct reserved venue, not a second visit to the first-day park.

    The real validator prohibits duplicate places across the whole trip,
    including implicitly retained protected activities on other dates.
    """
    source = SourceRecord(trip_id=trip_id, title="次日预约地点的隔离测试来源", url="fixture://proactive/fixed-appointment",
        provider="test_fixture", queried_at=datetime.now(UTC), confidence="high")
    session.add(source); await session.flush()
    place = PlaceCandidate(trip_id=trip_id, source_record_id=source.id, slug="fixed-appointment-venue",
        name="次日固定预约场馆（隔离测试夹具）", category="culture", neighborhood="南京",
        description="仅用于跨日保护回归的独立地点，不作为真实供应商证据", longitude=118.803, latitude=32.06,
        suggested_duration_minutes=60, estimated_cost_fen=0, rating=4, tags=[])
    session.add(place); await session.flush()
    appointment = Activity(day_plan_id=day_id, place_candidate_id=place.id, scheduled_time=time(11),
        duration_minutes=60, estimated_cost_fen=0, status="planned", position=0, schedule_locked=True, note="用户已预约11点")
    session.add(appointment); await session.flush()
    return appointment


async def candidate(sessions, trip_id, target, activities, update_id):
    async with sessions() as session:
        update = await session.get(TripUpdate, update_id)
        run = await prepare_update(session, update)
        assert run.status == "queued" and run.trigger_type == "proactive_weather"
        before = (await build_planning_context(session, trip_id)).model_dump(mode="json")
        snapshot = fixture_routes(CandidatePlanSnapshot(activities=[CandidateActivity(candidate_id=str(activity.id), day_date=target,
            place_candidate_id=place.id, planned_start_time=time(14 if index == 0 else 12), duration_minutes=60,
            estimated_cost_fen=0, transport_mode_to_here="walk", source_ids=[source.id], replaces_activity_id=activity.id)
            for index,(activity,place,source) in enumerate(activities)]))
        result = await validate_candidate_plan(session, trip_id, snapshot)
        assert result.valid, result.model_dump()
        revision = await save_plan_revision(session, run.id, before_snapshot=before, proposed_snapshot=snapshot,
            reason="博物院与公园同日顺序调整", difference_summary={}, validation_result=result.model_dump(mode="json"),
            source_ids=[source.id for _,_,source in activities], enrich_routes=False, commit=True)
        return revision.id, revision_presentation_hash(revision)


def test_pg_original_revision_accept_refresh_and_conflict_safe_undo(monkeypatch):
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        revision_id, shown_hash = await candidate(sessions, trip_id, target, activities, update_id)
        async with sessions() as session:
            update = await session.get(TripUpdate, update_id)
            assert await accept_update(session, update, 1, shown_hash)
        # New session models a page refresh, independent of identity-map state.
        async with sessions() as session:
            trip = await session.get(Trip, trip_id)
            activity = await session.get(Activity, activities[0][0].id)
            assert trip.version == 2 and activity.scheduled_time == time(14)
            assert (await session.get(PlanRevision, revision_id)).status == "accepted"
            update = await session.get(TripUpdate, update_id)
            assert update.accepted_trip_version == 2
        async def routes(session, trip, snapshot, **kwargs): return fixture_routes(snapshot)
        monkeypatch.setattr("app.candidate_route_service.enrich_candidate_routes", routes)
        async with sessions() as session:
            update = await session.get(TripUpdate, update_id)
            await undo_update(session, update, 2)
        async with sessions() as session:
            assert (await session.get(Trip, trip_id)).version == 3
            assert (await session.get(Activity, activities[0][0].id)).scheduled_time == time(10)
            assert (await session.get(TripUpdate, update_id)).status == "undone"
    asyncio.run(fixture_run(body))


def test_pg_automatic_pure_order_has_private_fresh_opening_receipt_and_original_accept():
    from app.travel_facts.models import (ResolvedFact, OpeningHoursValue, TimeScope)
    from types import SimpleNamespace
    class OfficialFixture:
        async def resolve_facts(self, requirements):
            # Private typed official fixture covers the exact requested future
            # date; not a claim that the real limited-date CMS currently does.
            results = []
            for req in requirements:
                value = OpeningHoursValue(intervals=[TimeScope(start=req.time_scope.start+timedelta(hours=9),end=req.time_scope.start+timedelta(hours=18))],
                    local_date=req.time_scope.start.date().isoformat(), timezone="Asia/Shanghai")
                results.append(SimpleNamespace(usable_as_current=True, resolution_status="resolved", value=value,
                    selected_fact=SimpleNamespace(fresh_until=datetime.now(UTC)+timedelta(seconds=30)), model_dump=lambda **kwargs:{"fixture":"official_date_schedule"}))
            return results
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        revision_id, shown_hash = await candidate(sessions, trip_id, target, activities, update_id)
        async with sessions() as session:
            state = await session.get(ProactiveTripState, trip_id)
            state.policy, state.authorized_at = "low_risk_auto", datetime.now(UTC)
            state.policy_version += 1
            await session.commit()
            trip = await session.get(Trip, trip_id); revision = await session.get(PlanRevision, revision_id)
            receipts = await automatic_receipts(session, trip, revision, adapter=OfficialFixture())
            assert all(receipts[key]["verified"] for key in ("cost","opening","constraints"))
            update = await session.get(TripUpdate, update_id)
            assert await accept_update(session, update, 1, shown_hash, automatic=True, receipts=receipts)
        async with sessions() as session:
            assert (await session.get(Trip, trip_id)).version == 2
            update = await session.get(TripUpdate, update_id)
            assert update.status == "accepted" and update.authorization["policy"] == "low_risk_auto"
            assert update.authorization["verification"]["cost"]["incremental_cost_fen"] == 0
    asyncio.run(fixture_run(body))


def test_pg_rejection_dedup_failure_throttle_and_undo_conflict(monkeypatch):
    import pytest
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        async with sessions() as session:
            row = await session.get(TripUpdate, update_id)
            row.status = "dismissed"; await session.commit()
            trip = await session.get(Trip, trip_id)
            again = await _record(session, trip, owner, "weather", {"fixture_condition":"elevated"}, {"different_evidence_id":"new"}, [], "same")
            assert again.id == update_id and again.status == "dismissed"
            await session.rollback()
        async def failure(*args,**kwargs): raise TimeoutError("supplier unavailable")
        monkeypatch.setattr("app.proactive.service.check_weather", failure)
        claim = await claim_check(sessions, trip_id=trip_id, owner=owner)
        assert claim
        await run_check(sessions, claim)
        assert await claim_check(sessions, trip_id=trip_id, owner=owner) is None
        assert await claim_check(sessions, trip_id=trip_id, owner=owner, refresh_expired=True) is None
        async with sessions() as session:
            state = await session.get(ProactiveTripState, trip_id)
            assert state.check_status == "unavailable" and state.next_check_at > datetime.now(UTC)+timedelta(hours=5)
            state.last_checked_at = datetime.now(UTC)-timedelta(minutes=6)
            await session.commit()
        # No active weather suggestion is required to recover a failed first
        # lookup, but only the explicit retry can shorten the six-hour timer.
        assert await claim_check(sessions, trip_id=trip_id, owner=owner) is None
        retried = await claim_check(sessions, trip_id=trip_id, owner=owner, refresh_expired=True)
        assert retried
        assert await claim_check(sessions, trip_id=trip_id, owner=owner, refresh_expired=True) is None
        await run_check(sessions, retried)
        async with sessions() as session:
            state = await session.get(ProactiveTripState, trip_id)
            assert state.check_status == "unavailable" and state.next_check_at > datetime.now(UTC)+timedelta(hours=5)
            update = await session.get(TripUpdate, update_id)
            update.status, update.accepted_trip_version = "accepted", 1
            trip = await session.get(Trip, trip_id); trip.version = 2
            await session.commit()
            with pytest.raises(ValueError, match="后续修改"):
                await undo_update(session, update, 2)
            assert (await session.get(Trip, trip_id)).version == 2
    asyncio.run(fixture_run(body))


def test_pg_generic_accept_preserves_other_day_and_reservation_and_rejects_widening():
    import pytest
    from copy import deepcopy
    from app.plan_revision_service import accept_plan_revision
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        async with sessions() as session:
            trip = await session.get(Trip, trip_id); trip.end_date = target + timedelta(days=1)
            day = DayPlan(trip_id=trip_id, date=trip.end_date, label="第二天", theme="固定预约", position=1, route_mode="walk")
            session.add(day); await session.flush()
            appointment = await fixed_appointment(session, trip_id, day.id)
            appointment_place = await session.get(PlaceCandidate, appointment.place_candidate_id)
            appointment_place_id, appointment_source_id = appointment_place.id, appointment_place.source_record_id
            await session.commit()
            appointment_id, appointment_day = appointment.id, day.date
        revision_id, shown_hash = await candidate(sessions, trip_id, target, activities, update_id)
        async with sessions() as session:
            revision = await session.get(PlanRevision, revision_id)
            valid = deepcopy(revision.proposed_snapshot)
            widened = deepcopy(valid)
            widened["activities"][0]["day_date"] = appointment_day.isoformat()
            revision.proposed_snapshot = widened
            await session.commit()
            with pytest.raises(ValueError, match="日期|范围"):
                await accept_plan_revision(session, revision_id)
            await session.rollback()
        async with sessions() as session:
            revision = await session.get(PlanRevision, revision_id)
            attack = deepcopy(valid)
            attack["activities"].append({**attack["activities"][1], "candidate_id":"appointment-change",
                "replaces_activity_id":str(appointment_id), "day_date":appointment_day.isoformat(),
                "place_candidate_id":str(appointment_place_id), "source_ids":[str(appointment_source_id)],
                "planned_start_time":"13:00:00", "locked":False})
            revision.proposed_snapshot = attack; await session.commit()
            with pytest.raises(ValueError, match="范围|保护"):
                await accept_plan_revision(session, revision_id)
            await session.rollback()
        async with sessions() as session:
            assert (await session.get(Trip, trip_id)).version == 1
            fixed = await session.get(Activity, appointment_id)
            assert fixed.scheduled_time == time(11) and fixed.schedule_locked and fixed.note == "用户已预约11点"
            revision = await session.get(PlanRevision, revision_id)
            revision.proposed_snapshot = valid; await session.commit()
            await accept_plan_revision(session, revision_id, expected_presentation_hash=shown_hash)
        async with sessions() as session:
            assert (await session.get(Trip, trip_id)).version == 2
            assert (await session.get(Activity, activities[0][0].id)).scheduled_time == time(14)
            fixed = await session.get(Activity, appointment_id)
            assert fixed.scheduled_time == time(11) and fixed.schedule_locked and fixed.note == "用户已预约11点"
            # Generic acceptance must populate the same undo/version record.
            update = await session.get(TripUpdate, update_id)
            assert update.status == "accepted" and update.accepted_trip_version == 2
    asyncio.run(fixture_run(body))


def test_pg_evidence_expiring_during_validation_rolls_back_original_accept(monkeypatch):
    import pytest
    import app.plan_revision_service as revision_service
    import app.proactive.service as proactive_service
    real_validator = revision_service.validate_candidate_plan
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        revision_id, shown_hash = await candidate(sessions, trip_id, target, activities, update_id)
        class Later(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.now(tz) + timedelta(minutes=20)
        async def slow_validation(*args, **kwargs):
            result = await real_validator(*args, **kwargs)
            # Simulate a slow DB after the entry guard without sleeping or
            # changing the real process clock/provider fixture timestamps.
            monkeypatch.setattr(proactive_service, "datetime", Later)
            return result
        monkeypatch.setattr(revision_service, "validate_candidate_plan", slow_validation)
        async with sessions() as session:
            update = await session.get(TripUpdate, update_id)
            with pytest.raises(ValueError, match="过期"):
                await accept_update(session, update, 1, shown_hash)
            await session.rollback()
        async with sessions() as session:
            assert (await session.get(Trip, trip_id)).version == 1
            assert (await session.get(Activity, activities[0][0].id)).scheduled_time == time(10)
            assert (await session.get(PlanRevision, revision_id)).status == "pending"
            assert (await session.get(TripUpdate, update_id)).status == "planning"
    asyncio.run(fixture_run(body))


def weather_fixture(now):
    """Real fact resolver with explicit synthetic provider data; no network."""
    from types import SimpleNamespace
    from app.companion_facts import CompanionFactAdapter
    async def geocode(name):
        return {"results": [{"id": 1, "name": "南京", "admin1": "江苏省", "country_code": "CN",
            "feature_code": "PPLA", "timezone": "Asia/Shanghai", "latitude": 32.06, "longitude": 118.8}]}
    async def gateway(subject, scope, now):
        start = scope.start.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        return SimpleNamespace(provider="open_meteo", latitude=32.06, longitude=118.8,
            queried_at=now.isoformat(), payload={"timezone": "UTC",
                "hourly_units": {"temperature_2m": "°C", "precipitation_probability": "%", "weather_code": "wmo code"},
                "hourly": {"time": [(start+timedelta(hours=i)).isoformat() for i in range(24)],
                    "temperature_2m": [20]*24, "precipitation_probability": [80]*24, "weather_code": [3]*24}})
    return CompanionFactAdapter(geocoder=geocode, weather_gateway=gateway, clock=lambda: now)


def test_pg_weather_checks_scheduled_places_excluded_from_unused_candidate_catalogue():
    from app.proactive.service import check_weather, scheduled_weather_places
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        async with sessions() as session:
            trip = await session.get(Trip, trip_id)
            context = await build_planning_context(session, trip_id)
            scheduled_ids = {str(place.id) for _,place,_ in activities}
            assert not scheduled_ids.intersection(str(place.id) for place in context.candidates)
            _, rows, _ = await current_rows(session, trip)
            scheduled = await scheduled_weather_places(session, trip_id, rows)
            assert set(scheduled) == scheduled_ids
            before = [(activity.id, activity.scheduled_time) for activity,_,_ in activities]
            now = datetime.now(UTC)
            status, message = await check_weather(session, trip, owner, now=now, fact_adapter=weather_fixture(now))
            assert status == "suggested" and "预览" in message
            await session.commit()
        async with sessions() as session:
            updates = list((await session.scalars(select(TripUpdate).where(TripUpdate.trip_id == trip_id,
                TripUpdate.id != update_id))).all())
            assert len(updates) == 1 and updates[0].kind == "weather"
            assert [item["id"] for item in updates[0].affected] == [str(activities[1][0].id)]
            assert updates[0].evidence["date"] == target.isoformat()
            hours = updates[0].evidence["facts"]
            assert len(hours) == 1
            assert datetime.fromisoformat(hours[0]["requirement"]["time_scope"]["start"]).hour == 12
            assert (await session.get(Trip, trip_id)).version == 1
            assert [(identity, (await session.get(Activity, identity)).scheduled_time) for identity,_ in before] == before
    asyncio.run(fixture_run(body))


def test_pg_promoted_weather_taxonomy_requires_the_same_persisted_identity_and_source():
    from app.place_content.provider import normalize_poi
    from app.place_content.repository import places
    from app.proactive.service import check_weather
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        poi_id = "B_WEATHER_"+uuid4().hex
        detail = normalize_poi({"id": poi_id, "name": "测试公园", "location": "118.801,32.06",
            "typecode": "110101", "type": "风景名胜;公园广场;公园"}, fetched_at=datetime.now(UTC))
        try:
            async with sessions() as session:
                park = await session.get(PlaceCandidate, activities[1][1].id)
                source = await session.get(SourceRecord, activities[1][2].id)
                park.tags = [f"canonical_place:{detail.ref.place_id}", f"provider_place:amap:{poi_id}"]
                source.provider = "amap"
                source.url = "https://www.amap.com/search?id=DIFFERENT_ID"
                await session.execute(places.insert().values(place_id=str(detail.ref.place_id), provider="amap",
                    namespace="poi", provider_place_id=poi_id, snapshot=detail.model_dump(mode="json")))
                await session.commit()
            async with sessions() as session:
                now = datetime.now(UTC)
                status, message = await check_weather(session, await session.get(Trip, trip_id), owner,
                    now=now, fact_adapter=weather_fixture(now))
                assert status == "unavailable" and "户外分类尚未核实" in message
                assert len(list((await session.scalars(select(TripUpdate).where(TripUpdate.trip_id == trip_id))).all())) == 1
                source = await session.get(SourceRecord, activities[1][2].id)
                source.url = detail.source.source_url
                await session.commit()
            async with sessions() as session:
                now = datetime.now(UTC)
                status, _ = await check_weather(session, await session.get(Trip, trip_id), owner,
                    now=now, fact_adapter=weather_fixture(now))
                assert status == "suggested"
                await session.commit()
            async with sessions() as session:
                updates = list((await session.scalars(select(TripUpdate).where(TripUpdate.trip_id == trip_id,
                    TripUpdate.id != update_id))).all())
                assert len(updates) == 1 and [item["id"] for item in updates[0].affected] == [str(activities[1][0].id)]
                assert (await session.get(Trip, trip_id)).version == 1
        finally:
            async with sessions() as session:
                await session.execute(delete(places).where(places.c.place_id == str(detail.ref.place_id)))
                await session.commit()
    asyncio.run(fixture_run(body))


def test_pg_weather_cannot_borrow_another_trips_source_record():
    from app.proactive.service import check_weather, scheduled_weather_places
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        other_trip_id = uuid4()
        park_id, original_source_id = activities[1][1].id, activities[1][2].id
        try:
            async with sessions() as session:
                session.add(Trip(id=other_trip_id, title="其他旅行的来源隔离夹具", destination="南京",
                    timezone="Asia/Shanghai", start_date=target, end_date=target))
                await session.flush()
                foreign_source = SourceRecord(trip_id=other_trip_id, title="另趟旅行的公园来源",
                    url="https://www.amap.com/search?id=B0019009MB", provider="AMap POI",
                    queried_at=datetime.now(UTC), confidence="high")
                session.add(foreign_source); await session.flush()
                park = await session.get(PlaceCandidate, park_id)
                park.source_record_id = foreign_source.id
                await session.commit()
            async with sessions() as session:
                trip = await session.get(Trip, trip_id)
                _, rows, _ = await current_rows(session, trip)
                before = {key:dict(item) for key,item in rows.items()}
                projection = await scheduled_weather_places(session, trip_id, rows)
                assert str(park_id) not in projection
                now = datetime.now(UTC)
                status, message = await check_weather(session, trip, owner, now=now, fact_adapter=weather_fixture(now))
                assert status == "unavailable" and "户外分类尚未核实" in message
                assert len(list((await session.scalars(select(TripUpdate).where(TripUpdate.trip_id == trip_id))).all())) == 1
                assert trip.version == 1
                assert (await current_rows(session, trip))[1] == before
        finally:
            async with sessions() as session:
                park = await session.get(PlaceCandidate, park_id)
                park.source_record_id = original_source_id
                await session.flush()
                await session.execute(delete(Trip).where(Trip.id == other_trip_id))
                await session.commit()
    asyncio.run(fixture_run(body))



def test_pg_page_open_rechecks_empty_old_version_once_after_activities_are_added(monkeypatch):
    checked=[]
    async def local_weather(session,trip,owner):
        _,rows,_=await current_rows(session,trip)
        checked.append((trip.version,len(rows)))
        return ("no_impact","无户外活动") if not rows else ("suggested","新活动已检查")
    monkeypatch.setattr("app.proactive.service.check_weather",local_weather)
    async def body(sessions,trip_id,owner,target,day_id,activities,update_id):
        async with sessions() as session:
            await session.execute(delete(Activity).where(Activity.day_plan_id==day_id))
            update=await session.get(TripUpdate,update_id)
            update.status="dismissed"
            state=await session.get(ProactiveTripState,trip_id)
            state.policy="low_risk_auto";state.policy_version=7
            await session.commit()
        empty_claim=await claim_check(sessions,trip_id=trip_id,owner=owner)
        assert empty_claim
        await run_check(sessions,empty_claim)
        assert checked==[(1,0)]
        assert await claim_check(sessions,trip_id=trip_id,owner=owner) is None
        async with sessions() as session:
            trip=await session.get(Trip,trip_id)
            trip.version=2
            session.add(Activity(day_plan_id=day_id,place_candidate_id=activities[1][1].id,
                scheduled_time=time(12),duration_minutes=60,estimated_cost_fen=0,status="planned",position=0))
            await session.commit()
        # Unattended scheduling keeps its six-hour reservation. Only opening
        # this concrete trip invalidates the old version's empty verdict.
        assert await claim_check(sessions) is None
        new_claim=await claim_check(sessions,trip_id=trip_id,owner=owner)
        assert new_claim
        assert await claim_check(sessions,trip_id=trip_id,owner=owner) is None
        await run_check(sessions,new_claim)
        assert checked==[(1,0),(2,1)]
        assert await claim_check(sessions,trip_id=trip_id,owner=owner) is None
        async with sessions() as session:
            logs=list((await session.scalars(select(ProactiveCheck).where(ProactiveCheck.trip_id==trip_id)
                .order_by(ProactiveCheck.checked_at))).all())
            assert [log.details["trip_version"] for log in logs]==[1,2]
            state=await session.get(ProactiveTripState,trip_id)
            assert state.check_status=="suggested" and state.next_check_at>datetime.now(UTC)+timedelta(hours=5)
            assert state.policy=="low_risk_auto" and state.policy_version==7
            assert (await session.get(TripUpdate,update_id)).status=="dismissed"
            assert (await session.get(Trip,trip_id)).version==2
    asyncio.run(fixture_run(body))


def test_pg_version_change_does_not_steal_active_lease_or_bypass_owner():
    import pytest
    async def body(sessions,trip_id,owner,target,day_id,activities,update_id):
        now=datetime.now(UTC)
        async with sessions() as session:
            trip=await session.get(Trip,trip_id);trip.version=2
            state=await session.get(ProactiveTripState,trip_id)
            state.last_checked_at=now;state.next_check_at=now+timedelta(hours=6)
            state.check_status="checking";state.lease_token="active-owner-lease";state.lease_until=now+timedelta(minutes=4)
            session.add(ProactiveCheck(trip_id=trip_id,checked_at=now,status="no_impact",details={"trip_version":1}))
            await session.commit()
        assert await claim_check(sessions,trip_id=trip_id,owner=owner) is None
        with pytest.raises(PermissionError):
            await claim_check(sessions,trip_id=trip_id,owner=owner+"-other")
        async with sessions() as session:
            state=await session.get(ProactiveTripState,trip_id)
            assert state.lease_token=="active-owner-lease" and state.next_check_at==now+timedelta(hours=6)
            state.lease_until=None;state.lease_token=None;state.check_status="no_impact"
            await session.commit()
        claim=await claim_check(sessions,trip_id=trip_id,owner=owner)
        assert claim and claim[1]==owner and claim[2]!="active-owner-lease"
    asyncio.run(fixture_run(body))


def test_pg_latest_failed_attempt_does_not_reuse_older_version_to_bypass_retry_cooldown():
    async def body(sessions,trip_id,owner,target,day_id,activities,update_id):
        now=datetime.now(UTC)
        async with sessions() as session:
            trip=await session.get(Trip,trip_id);trip.version=2
            state=await session.get(ProactiveTripState,trip_id)
            state.last_checked_at=now;state.next_check_at=now+timedelta(hours=6)
            state.check_status="unavailable"
            session.add(ProactiveCheck(trip_id=trip_id,checked_at=now-timedelta(minutes=1),status="no_impact",details={"trip_version":1}))
            session.add(ProactiveCheck(trip_id=trip_id,checked_at=now,status="unavailable",details={"message":"supplier failed"}))
            await session.commit()
        assert await claim_check(sessions,trip_id=trip_id,owner=owner) is None
        assert await claim_check(sessions,trip_id=trip_id,owner=owner,refresh_expired=True) is None
        async with sessions() as session:
            state=await session.get(ProactiveTripState,trip_id)
            state.last_checked_at=now-timedelta(minutes=6)
            await session.commit()
        assert await claim_check(sessions,trip_id=trip_id,owner=owner) is None
        assert await claim_check(sessions,trip_id=trip_id,owner=owner,refresh_expired=True)
    asyncio.run(fixture_run(body))
