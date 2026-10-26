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
from app.proactive.models import ProactiveTripState, TripUpdate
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
