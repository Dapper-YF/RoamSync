"""Synthetic PostgreSQL/API evidence; run only on the explicit isolated test DB.

No schema reset, external provider, production fixture, or model request.
"""
import asyncio
import os
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.database import (Activity, ActivityExecution, DayPlan, PlanRevision, PlanningRun,
                          PlaceCandidate, SourceRecord, Trip, TripArrangementItem, TripExecution, get_session)
from app.main import app
from app.repository import create_trip
from app.schemas import TripCreate


@pytest.fixture
def sample(request):
    # Global conftest validates the dedicated test-name token before imports.
    engine = create_async_engine(os.environ['DATABASE_URL'], poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async def setup():
        async with sessions() as session:
            start = datetime.now(UTC).date() + timedelta(days=request.param) if hasattr(request, 'param') else date(2099, 11, 1)
            trip = await create_trip(session, TripCreate(title='synthetic journey management', destination='南京市',
                accommodation='保留的酒店', accommodation_poi_id='fixture-hotel', accommodation_longitude=118.8,
                accommodation_latitude=32.05, start_date=start, end_date=start + timedelta(days=2)), commit=False)
            days = list((await session.scalars(select(DayPlan).where(DayPlan.trip_id == trip.id).order_by(DayPlan.position))).all())
            source = SourceRecord(trip_id=trip.id, title='synthetic fixture', url='https://fixture.invalid/journey', provider='fixture', queried_at=datetime.now(UTC), confidence='low')
            session.add(source); await session.flush()
            activities = []
            for index, day in [(0, days[0]), (1, days[2])]:
                place = PlaceCandidate(trip_id=trip.id, source_record_id=source.id, slug=str(uuid4()), name=f'固定预约{index}', category='sight', neighborhood='fixture', description='synthetic fixture only', longitude=118.8, latitude=32.05, suggested_duration_minutes=30, estimated_cost_fen=0, rating=0, tags=[])
                session.add(place); await session.flush()
                activity = Activity(day_plan_id=day.id, place_candidate_id=place.id, scheduled_time=time(10), duration_minutes=30, estimated_cost_fen=0, status='planned', schedule_locked=True, position=0)
                session.add(activity); await session.flush(); activities.append(activity)
            window = TripArrangementItem(trip_id=trip.id, kind='free_window', label='明确午休留白', identity_key='window:fixture', source_ref='fixture:explicit', decision_ref='fixture:explicit', day_date=days[1].date, start_time=time(12), end_time=time(13))
            session.add(window)
            run = PlanningRun(trip_id=trip.id, run_type='replan', status='awaiting_confirmation', user_request='synthetic stale candidate', base_trip_version=trip.version)
            session.add(run); await session.flush()
            revision = PlanRevision(trip_id=trip.id, planning_run_id=run.id, revision_number=1, proposed_snapshot={'activities': []}, before_snapshot={}, validation_result={'valid': True}, status='pending')
            session.add(revision); await session.commit()
            return SimpleNamespace(id=trip.id, days=days, activities=activities, revision_id=revision.id, sessions=sessions)
    fixture = asyncio.run(setup())
    async def isolated_session():
        async with sessions() as session:
            yield session
    previous = app.dependency_overrides.get(get_session)
    app.dependency_overrides[get_session] = isolated_session
    try:
        yield fixture
    finally:
        if previous is None: app.dependency_overrides.pop(get_session, None)
        else: app.dependency_overrides[get_session] = previous
        async def cleanup():
            async with sessions() as session:
                await session.execute(delete(Trip).where(Trip.id == fixture.id)); await session.commit()
            await engine.dispose()
        asyncio.run(cleanup())


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test')


async def snapshot(sample):
    async with sample.sessions() as session:
        trip = await session.get(Trip, sample.id)
        days = (await session.execute(select(DayPlan.id, DayPlan.date, DayPlan.position, DayPlan.label, DayPlan.theme).where(DayPlan.trip_id == sample.id).order_by(DayPlan.date))).all()
        activities = (await session.execute(select(Activity.id, Activity.day_plan_id, Activity.place_candidate_id, Activity.scheduled_time, Activity.duration_minutes, Activity.schedule_locked, Activity.status, Activity.version).join(DayPlan).where(DayPlan.trip_id == sample.id).order_by(Activity.id))).all()
        windows = (await session.execute(select(TripArrangementItem.id, TripArrangementItem.day_date, TripArrangementItem.start_time, TripArrangementItem.end_time).where(TripArrangementItem.trip_id == sample.id))).all()
        executions = (await session.execute(select(TripExecution.id, TripExecution.status, TripExecution.current_date, TripExecution.current_day_plan_id, TripExecution.current_activity_id).where(TripExecution.trip_id == sample.id))).all()
        return dict(version=trip.version, accommodation=trip.accommodation, accommodation_poi_id=trip.accommodation_poi_id, start=trip.start_date, end=trip.end_date, days=[tuple(d) for d in days], activities=[tuple(a) for a in activities], windows=[tuple(w) for w in windows], executions=[tuple(e) for e in executions])


def test_rename_and_lodging_update_keep_other_days_bookings_and_explicit_blank(sample):
    async def scenario():
        before = await snapshot(sample)
        async with client() as api:
            result = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'title': 'new title', 'accommodation': '新住宿待核实', 'accommodation_poi_id': '', 'accommodation_address': '', 'accommodation_district': '', 'accommodation_longitude': None, 'accommodation_latitude': None})
            assert result.status_code == 200, result.text
            assert result.json()['accommodation_longitude'] is None
        after = await snapshot(sample)
        assert after['version'] == before['version'] + 1
        for key in ['days', 'activities', 'windows', 'executions', 'start', 'end']: assert after[key] == before[key]
        assert after['accommodation'] == '新住宿待核实' and after['accommodation_poi_id'] == ''
    asyncio.run(scenario())


def test_date_extension_preserves_original_day_identity_activity_booking_blank_and_hotel(sample):
    async def scenario():
        before = await snapshot(sample)
        async with client() as api:
            result = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'end_date': '2099-11-04'})
            assert result.status_code == 200, result.text
        after = await snapshot(sample)
        assert after['days'][:3] == before['days']
        assert len(after['days']) == 4
        for key in ['activities', 'windows', 'accommodation', 'accommodation_poi_id']: assert after[key] == before[key]
        assert after['days'][3][1] == date(2099, 11, 4)
    asyncio.run(scenario())


def test_date_shortening_without_confirmation_preserves_everything(sample):
    async def scenario():
        before = await snapshot(sample)
        async with client() as api:
            response = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'end_date': '2099-11-02'})
            assert response.status_code == 409
        assert await snapshot(sample) == before
    asyncio.run(scenario())


def test_confirmed_future_day_removal_keeps_non_target_bookings_blank_and_hotel(sample):
    async def scenario():
        before = await snapshot(sample)
        async with client() as api:
            response = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'end_date': '2099-11-02', 'confirm_day_removal': True})
            assert response.status_code == 200, response.text
        after = await snapshot(sample)
        assert after['days'] == before['days'][:2]
        assert after['activities'] == [a for a in before['activities'] if a[1] == sample.days[0].id]
        assert after['windows'] == before['windows'] and after['accommodation'] == before['accommodation']
        assert after['version'] == before['version'] + 1
    asyncio.run(scenario())


def test_confirmation_cannot_bypass_explicit_blank_window_validation(sample):
    async def scenario():
        before = await snapshot(sample)
        async with client() as api:
            result = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'end_date': '2099-11-01', 'confirm_day_removal': True})
            assert result.status_code == 422, result.text
        assert await snapshot(sample) == before
    asyncio.run(scenario())


@pytest.mark.parametrize('status', ['in_progress', 'paused'])
def test_confirmation_cannot_remove_live_execution_day_or_activity(sample, status):
    async def scenario():
        async with sample.sessions() as session:
            execution = TripExecution(trip_id=sample.id, status=status, current_date=sample.days[2].date, current_day_plan_id=sample.days[2].id, current_activity_id=sample.activities[1].id, itinerary_version=1, actual_started_at=datetime.now(UTC))
            session.add(execution); await session.flush()
            session.add(ActivityExecution(trip_execution_id=execution.id, activity_id=sample.activities[1].id, status='in_progress', actual_started_at=datetime.now(UTC)))
            await session.commit()
        before = await snapshot(sample)
        async with client() as api:
            response = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'end_date': '2099-11-02', 'confirm_day_removal': True})
            assert response.status_code == 422, response.text
            assert '正在执行或已暂停' in response.text
        assert await snapshot(sample) == before
    asyncio.run(scenario())


def test_confirmation_cannot_erase_completed_activity_history(sample):
    async def scenario():
        async with sample.sessions() as session:
            activity = await session.get(Activity, sample.activities[1].id); activity.status = 'completed'
            await session.commit()
        before = await snapshot(sample)
        async with client() as api:
            result = await api.put(f'/api/v1/trips/{sample.id}', json={'version': before['version'], 'end_date': '2099-11-02', 'confirm_day_removal': True})
            assert result.status_code == 422, result.text
            assert '已留下实际进度' in result.text
        assert await snapshot(sample) == before
    asyncio.run(scenario())


def test_archive_restore_keep_content_advance_version_and_fence_old_candidate(sample):
    async def scenario():
        before = await snapshot(sample)
        async with client() as api:
            archived = await api.post(f'/api/v1/trips/{sample.id}/management/archive', json={'version': before['version']})
            assert archived.status_code == 200, archived.text
            assert archived.json()['status'] == 'archived'
            stale_restore = await api.post(f'/api/v1/trips/{sample.id}/restore', json={'version': before['version']})
            assert stale_restore.status_code == 409
            restored = await api.post(f'/api/v1/trips/{sample.id}/restore', json={'version': archived.json()['version']})
            assert restored.status_code == 200, restored.text
            assert restored.json()['status'] == 'upcoming'
            stale_accept = await api.post(f'/api/v1/plan-revisions/{sample.revision_id}/accept')
            assert stale_accept.status_code == 409, stale_accept.text
            assert stale_accept.json()['detail'] == 'formal trip changed after planning started'
        after = await snapshot(sample)
        assert after['version'] == before['version'] + 2
        for key in before.keys() - {'version'}: assert after[key] == before[key]
    asyncio.run(scenario())


@pytest.mark.parametrize('sample,expected', [(-20, 'completed'), (0, 'active')], indirect=['sample'])
def test_restore_uses_current_date_instead_of_old_phase(sample, expected):
    async def scenario():
        async with sample.sessions() as session:
            trip = await session.get(Trip, sample.id)
            trip.archived_at = datetime.now(UTC); await session.commit()
        async with client() as api:
            result = await api.post(f'/api/v1/trips/{sample.id}/restore', json={'version': 1})
            assert result.status_code == 200, result.text
            assert result.json()['status'] == expected
    asyncio.run(scenario())
