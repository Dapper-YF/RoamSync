"""Generic Accept HTTP regressions, using the shared synthetic proactive fixture.

Provider records/routes are deterministic test fixtures, never live evidence.
The root integration run owns the isolated DB; this file performs no reset.
"""
import asyncio
from copy import deepcopy
from datetime import UTC, datetime, time, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

import app.main as main
from app.database import (Activity, ActivityExecution, DayPlan, Expense, PlanRevision,
                          PlanningRun, RouteLeg, Trip, TripArrangementItem,
                          TripExecution, TripPreferences, get_session)
from app.proactive.models import ProactiveCheck, ProactiveTripState, TripUpdate
from app.travel_preferences.contracts import TravelPreferences
from app.travel_preferences.service import preferences
from test_proactive_updates_pg import candidate, fixture_run


@pytest.mark.parametrize('message', ['天气证据已过期，正式安排未改，请重新检查',
    '建议改变日期或移到了已开始的时段', '长期偏好已再次变化，请查看最新影响建议'])
def test_generic_accept_guard_message_is_readable_conflict(monkeypatch, message):
    monkeypatch.setattr(main, 'accept_plan_revision', AsyncMock(side_effect=ValueError(message)))
    with pytest.raises(HTTPException) as caught:
        asyncio.run(main.accept_plan_revision_endpoint(uuid4(), session=object()))
    assert caught.value.status_code == 409 and caught.value.detail == message


async def owned_snapshot(sessions, trip_id, owner):
    """Compare complete owned business rows, not only the itinerary version."""
    days = select(DayPlan.id).where(DayPlan.trip_id == trip_id)
    activities = select(Activity.id).where(Activity.day_plan_id.in_(days))
    scopes = [
        (Trip.__table__, Trip.id == trip_id), (DayPlan.__table__, DayPlan.trip_id == trip_id),
        (Activity.__table__, Activity.day_plan_id.in_(days)), (RouteLeg.__table__, RouteLeg.day_plan_id.in_(days)),
        (TripPreferences.__table__, TripPreferences.trip_id == trip_id),
        (TripArrangementItem.__table__, TripArrangementItem.trip_id == trip_id),
        (TripExecution.__table__, TripExecution.trip_id == trip_id),
        (ActivityExecution.__table__, ActivityExecution.activity_id.in_(activities)),
        (Expense.__table__, Expense.trip_id == trip_id),
        (PlanningRun.__table__, PlanningRun.trip_id == trip_id), (PlanRevision.__table__, PlanRevision.trip_id == trip_id),
        (TripUpdate.__table__, TripUpdate.trip_id == trip_id),
        (ProactiveTripState.__table__, ProactiveTripState.trip_id == trip_id),
        (ProactiveCheck.__table__, ProactiveCheck.trip_id == trip_id),
        (preferences, preferences.c.owner_id == owner),
    ]
    async with sessions() as session:
        return {table.name: [dict(row) for row in (await session.execute(select(table).where(scope)
            .order_by(*table.primary_key.columns))).mappings().all()] for table, scope in scopes}


@pytest.mark.parametrize('case,message', [('cross_day', '日期'), ('expired_weather', '天气证据已过期'),
    ('preferences_changed_again', '长期偏好已再次变化')])
def test_pg_generic_accept_denies_invalid_proactive_suggestion_without_any_owned_write(case, message):
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        if case == 'cross_day':
            async with sessions() as session:
                trip = await session.get(Trip, trip_id)
                trip.end_date = target + timedelta(days=1)
                day = DayPlan(trip_id=trip_id, date=trip.end_date, label='第二天', theme='保留固定预约', position=1, route_mode='walk')
                session.add(day); await session.flush()
                session.add(Activity(day_plan_id=day.id, place_candidate_id=activities[1][1].id,
                    scheduled_time=time(11), duration_minutes=60, estimated_cost_fen=0, status='planned',
                    position=0, schedule_locked=True, note='用户已预约11点'))
                await session.commit()
        revision_id, _ = await candidate(sessions, trip_id, target, activities, update_id)
        async with sessions() as session:
            update = await session.get(TripUpdate, update_id)
            if case == 'cross_day':
                revision = await session.get(PlanRevision, revision_id)
                widened = deepcopy(revision.proposed_snapshot)
                widened['activities'][0]['day_date'] = (target + timedelta(days=1)).isoformat()
                revision.proposed_snapshot = widened
            elif case == 'expired_weather':
                update.evidence = {**update.evidence, 'expires_at': (datetime.now(UTC) - timedelta(seconds=1)).isoformat()}
            else:
                # This candidate arose from an earlier explicit preference save;
                # the user subsequently saved different preferences again.
                update.kind = 'preferences'
                update.evidence = {'date': target.isoformat(), 'explicit_save': True,
                    'changes': {'interests': {'before': ['公园'], 'after': ['博物馆']}}}
                run = await session.get(PlanningRun, update.planning_run_id)
                run.trigger_type = 'proactive_preferences'
                payload = TravelPreferences(interests=['茶馆']).model_dump(mode='json')
                statement = insert(preferences).values(owner_id=owner, payload=payload, updated_at=datetime.now(UTC))
                await session.execute(statement.on_conflict_do_update(index_elements=[preferences.c.owner_id],
                    set_={'payload': statement.excluded.payload, 'updated_at': statement.excluded.updated_at}))
            await session.commit()
        before = await owned_snapshot(sessions, trip_id, owner)
        async def isolated_session():
            async with sessions() as session:
                yield session
        previous = main.app.dependency_overrides.get(get_session)
        main.app.dependency_overrides[get_session] = isolated_session
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test') as api:
                response = await api.post(f'/api/v1/plan-revisions/{revision_id}/accept')
                assert response.status_code == 409, response.text
                assert message in response.json()['detail']
        finally:
            if previous is None: main.app.dependency_overrides.pop(get_session, None)
            else: main.app.dependency_overrides[get_session] = previous
        assert await owned_snapshot(sessions, trip_id, owner) == before
    asyncio.run(fixture_run(body))
