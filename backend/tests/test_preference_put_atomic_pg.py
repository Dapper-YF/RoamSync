"""Real preference PUT + impact queue transaction, isolated even within a test DB.

Each scenario owns a random schema and owner. Schema translation prevents the
legacy unowned-trip scan from touching fixtures belonging to another test.
No provider calls, production destination, reset, Docker, or database creation.
"""
import asyncio
from copy import deepcopy
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.database import Activity, Base, DayPlan, PlaceCandidate, SourceRecord, Trip
from app.proactive.models import TripUpdate
from app.proactive.service import ensure_state
import app.proactive.service as proactive
from app.travel_preferences.contracts import TravelPreferences
from app.travel_preferences.routes import create_router as create_preference_router
from app.travel_preferences.service import PreferenceService, metadata, preferences


async def isolated_preferences(body):
    schema = 'pref_atomic_test_' + uuid4().hex
    owner = 'pref-atomic-owner-' + uuid4().hex
    trip_id = uuid4()
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool,
        execution_options={'schema_translate_map': {None: schema}})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    created = False
    try:
        async with engine.begin() as connection:
            # The identifier consists exclusively of a fixed prefix and UUID hex.
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.run_sync(Base.metadata.create_all)
            await connection.run_sync(metadata.create_all)
        created = True
        async with sessions() as session:
            target = datetime.now(UTC).date() + timedelta(days=2)
            trip = Trip(id=trip_id, title='synthetic preference transaction', destination='南京',
                start_date=target, end_date=target, timezone='Asia/Shanghai')
            session.add(trip); await session.flush()
            day = DayPlan(trip_id=trip_id, date=target, label='第一天', theme='博物馆', position=0, route_mode='walk')
            source = SourceRecord(trip_id=trip_id, title='synthetic fixture', url='https://fixture.invalid/preference',
                provider='fixture', queried_at=datetime.now(UTC), confidence='low')
            session.add_all([day, source]); await session.flush()
            place = PlaceCandidate(trip_id=trip_id, source_record_id=source.id, slug='museum-fixture', name='博物馆',
                category='culture', neighborhood='fixture', description='synthetic only', longitude=118.8, latitude=32.06,
                suggested_duration_minutes=60, estimated_cost_fen=0, rating=0, tags=['博物馆'])
            session.add(place); await session.flush()
            activity = Activity(day_plan_id=day.id, place_candidate_id=place.id, scheduled_time=time(10),
                duration_minutes=60, estimated_cost_fen=0, status='planned', position=0)
            session.add(activity); await session.flush()
            await ensure_state(session, trip_id, owner)
            await session.commit()
            activity_id = activity.id
        # The sessions-enabled route uses this service's PostgreSQL insert
        # helper; all reads/writes use the supplied real async sessions.
        service = PreferenceService(SimpleNamespace(dialect=SimpleNamespace(name='postgresql')), None)
        app = FastAPI()
        app.include_router(create_preference_router(service, lambda: owner, sessions=sessions))
        await body(app, sessions, trip_id, activity_id, owner)
    finally:
        if created:
            async with sessions() as session:
                await session.execute(delete(preferences).where(preferences.c.owner_id == owner))
                await session.execute(delete(Trip).where(Trip.id == trip_id))
                await session.commit()
            async with engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await engine.dispose()


async def rows(sessions, owner, trip_id, activity_id):
    async with sessions() as session:
        payload = await session.scalar(select(preferences.c.payload).where(preferences.c.owner_id == owner))
        updates = list((await session.scalars(select(TripUpdate).where(TripUpdate.trip_id == trip_id,
            TripUpdate.owner_id == owner, TripUpdate.kind == 'preferences').order_by(TripUpdate.created_at, TripUpdate.id))).all())
        trip = await session.get(Trip, trip_id)
        activity = await session.get(Activity, activity_id)
        return {'payload': deepcopy(payload), 'updates': [deepcopy(row.evidence) for row in updates],
            'version': trip.version, 'activity': (activity.id, activity.scheduled_time, activity.duration_minutes, activity.status, activity.version)}


async def seed_preferences(sessions, owner, initial):
    if initial is None:
        return TravelPreferences().model_dump(mode='json')
    payload = TravelPreferences(interests=initial).model_dump(mode='json')
    async with sessions() as session:
        await session.execute(insert(preferences).values(owner_id=owner, payload=payload, updated_at=datetime.now(UTC)))
        await session.commit()
    return payload


@pytest.mark.parametrize('initial', [None, ['公园']], ids=['first-save-default-row', 'existing-owner-row'])
def test_pg_actual_preference_put_queues_saved_before_after_without_clobbering_old_values(initial):
    async def body(app, sessions, trip_id, activity_id, owner):
        old = await seed_preferences(sessions, owner, initial)
        baseline = await rows(sessions, owner, trip_id, activity_id)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            first = await api.put('/api/v1/me/travel-preferences', json=TravelPreferences(interests=['博物馆']).model_dump(mode='json'))
            assert first.status_code == 200, first.text
            saved = await rows(sessions, owner, trip_id, activity_id)
            assert saved['payload']['interests'] == ['博物馆']
            assert len(saved['updates']) == 1
            assert saved['updates'][0]['changes']['interests'] == {'before': old['interests'], 'after': ['博物馆']}
            second = await api.put('/api/v1/me/travel-preferences', json=TravelPreferences(interests=['茶馆']).model_dump(mode='json'))
            assert second.status_code == 200, second.text
        latest = await rows(sessions, owner, trip_id, activity_id)
        assert latest['payload']['interests'] == ['茶馆']
        assert len(latest['updates']) == 2
        assert latest['updates'][1]['changes']['interests'] == {'before': ['博物馆'], 'after': ['茶馆']}
        assert latest['version'] == baseline['version'] and latest['activity'] == baseline['activity']
    asyncio.run(isolated_preferences(body))


@pytest.mark.parametrize('initial', [None, ['公园']], ids=['first-save-default-row', 'existing-owner-row'])
def test_pg_queue_failure_rolls_back_payload_and_flushed_impacts_and_retry_sees_original_before(monkeypatch, initial):
    real_queue = proactive.queue_preference_impacts
    attempts = []
    staged = []
    async def failing_once(session, owner, before, after):
        attempts.append(deepcopy(before))
        original_flush = session.flush
        async def flush_then_fail(*args, **kwargs):
            await original_flush(*args, **kwargs)
            pending = list((await session.scalars(select(TripUpdate).where(TripUpdate.owner_id == owner,
                TripUpdate.kind == 'preferences'))).all())
            if pending:
                staged.extend(deepcopy(row.evidence) for row in pending)
                raise RuntimeError('synthetic queue failure after impact flush, before commit')
        if len(attempts) == 1:
            session.flush = flush_then_fail
            try:
                return await real_queue(session, owner, before, after)
            finally:
                session.flush = original_flush
        return await real_queue(session, owner, before, after)
    monkeypatch.setattr(proactive, 'queue_preference_impacts', failing_once)
    async def body(app, sessions, trip_id, activity_id, owner):
        expected_before = await seed_preferences(sessions, owner, initial)
        baseline = await rows(sessions, owner, trip_id, activity_id)
        request = TravelPreferences(interests=['博物馆']).model_dump(mode='json')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url='http://test') as api:
            failed = await api.put('/api/v1/me/travel-preferences', json=request)
            assert failed.status_code == 500, failed.text
            assert staged, 'the failure must occur after a real TripUpdate insert was flushed'
            assert await rows(sessions, owner, trip_id, activity_id) == baseline
            retry = await api.put('/api/v1/me/travel-preferences', json=request)
            assert retry.status_code == 200, retry.text
        assert len(attempts) == 2 and attempts[0] == attempts[1] == expected_before
        saved = await rows(sessions, owner, trip_id, activity_id)
        assert saved['payload'] == request and len(saved['updates']) == 1
        assert saved['updates'][0]['changes']['interests'] == {'before': expected_before['interests'], 'after': ['博物馆']}
        assert saved['version'] == baseline['version'] and saved['activity'] == baseline['activity']
    asyncio.run(isolated_preferences(body))
