"""Current-location first-leg lifecycle against isolated SQL; fixture routes only."""
import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func, update

from app.database import NavigationSession, TripExecution, Trip, session_factory
from app.demo_seed import DEMO_TRIP_ID
from app.main import app
from app.navigation.start_navigation import start_navigation, NavigationStartConflictError
from app.navigation.providers import RoutingResult, RoutingProviderError
from app.schemas import NavigationStartRequest


class FixtureRoute:
    def __init__(self): self.calls = []
    async def route(self, request):
        self.calls.append(request)
        return RoutingResult(distance_meters=600, duration_minutes=10, eta=datetime.now(UTC)+timedelta(minutes=10),
            provider='fixture', provider_metadata={'duration_seconds':600}, path=(request.origin,request.destination))


def payload(target, **changes):
    data = {'expected_itinerary_version':1, 'expected_target_activity_id':target, 'travel_mode':'walk',
        'origin':{'position':{'longitude':120.1,'latitude':30.2}, 'coordinate_system':'gcj02',
            'observed_at':datetime.now(UTC).isoformat(), 'accuracy_meters':8, 'source':'real_gps'}}
    data.update(changes)
    return NavigationStartRequest.model_validate(data)


def test_current_location_starts_at_first_stop_and_retries_resume_without_duplicate_or_skipping():
    with TestClient(app) as client:
        assert client.post('/api/v1/demo/reset').status_code == 200
        day = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]
        target = day['activities'][0]['id']
        request, provider = payload(target), FixtureRoute()
        async def scenario():
            async with session_factory() as db:
                result = await start_navigation(db,DEMO_TRIP_ID,request,provider=provider)
                nav = result.navigation_session
                assert nav.from_activity_id is None and nav.formal_route_leg_id is None
                assert str(nav.to_activity_id) == target and nav.observation_source == 'real_gps'
                assert nav.origin.longitude == 120.1 and nav.current_duration_minutes == 10
                assert result.execution.current_activity_id == UUID(target)
                assert result.execution.activities[0].status == 'pending'
            async with session_factory() as db:
                repeated = await start_navigation(db,DEMO_TRIP_ID,request,provider=provider)
                assert repeated.resumed and repeated.navigation_session.id == nav.id
                assert await db.scalar(select(func.count()).select_from(NavigationSession).where(NavigationSession.trip_id == DEMO_TRIP_ID)) == 1
            assert len(provider.calls) == 1
            return nav
        nav = asyncio.run(scenario())
        read = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/execution-progress')
        assert read.status_code == 200, read.text
        assert read.json()['navigation_session']['from_activity_id'] is None
        assert client.post(f'/api/v1/navigation-sessions/{nav.id}/actions',json={'action':'cancel'}).status_code == 200
        async def again():
            async with session_factory() as db:
                with pytest.raises(NavigationStartConflictError,match='已经结束'):
                    await start_navigation(db,DEMO_TRIP_ID,request,provider=provider)
            async with session_factory() as db:
                result = await start_navigation(db,DEMO_TRIP_ID,payload(target),provider=provider)
                assert result.navigation_session.id != nav.id and result.execution.current_activity_id == UUID(target)
        asyncio.run(again())


def test_provider_failure_and_stale_target_create_no_execution_or_session():
    with TestClient(app) as client:
        client.post('/api/v1/demo/reset')
        day = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]
        class Failed:
            async def route(self, request): raise RoutingProviderError('fixture unavailable')
        async def scenario():
            async with session_factory() as db:
                with pytest.raises(RoutingProviderError):
                    await start_navigation(db,DEMO_TRIP_ID,payload(day['activities'][0]['id']),provider=Failed())
            async with session_factory() as db:
                with pytest.raises(NavigationStartConflictError,match='目标已经变化'):
                    await start_navigation(db,DEMO_TRIP_ID,payload(day['activities'][1]['id']),provider=FixtureRoute())
            async with session_factory() as db:
                assert await db.scalar(select(func.count()).select_from(NavigationSession).where(NavigationSession.trip_id == DEMO_TRIP_ID)) == 0
                assert await db.scalar(select(func.count()).select_from(TripExecution).where(TripExecution.trip_id == DEMO_TRIP_ID)) == 0
        asyncio.run(scenario())


def test_late_route_cannot_write_after_itinerary_change():
    with TestClient(app) as client:
        client.post('/api/v1/demo/reset')
        target = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]['activities'][0]['id']
        class ChangeVersion(FixtureRoute):
            async def route(self, request):
                # A separate transaction must be able to write while the provider
                # waits; no trip/execution lock is held across the network call.
                async with session_factory() as db:
                    await db.execute(update(Trip).where(Trip.id==DEMO_TRIP_ID).values(version=2))
                    await db.commit()
                return await super().route(request)
        async def scenario():
            async with session_factory() as db:
                with pytest.raises(NavigationStartConflictError,match='已经更新'):
                    await start_navigation(db,DEMO_TRIP_ID,payload(target),provider=ChangeVersion())
            async with session_factory() as db:
                assert await db.scalar(select(func.count()).select_from(NavigationSession).where(NavigationSession.trip_id == DEMO_TRIP_ID)) == 0
        asyncio.run(scenario())


def test_concurrent_same_start_converges_after_real_route_without_duplicate():
    with TestClient(app) as client:
        client.post('/api/v1/demo/reset')
        target = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]['activities'][0]['id']
        request, provider = payload(target), FixtureRoute()
        async def once():
            async with session_factory() as db:
                return (await start_navigation(db,DEMO_TRIP_ID,request,provider=provider)).navigation_session.id
        async def scenario():
            first, second = await asyncio.gather(once(),once())
            assert first == second
        asyncio.run(scenario())


def test_api_ingestion_refresh_and_manual_arrival_keep_same_first_target(monkeypatch):
    import app.main as main
    from app.navigation.observation_ingestion import ingest_navigation_observation, NavigationObservationConflictError
    from app.schemas import NavigationObservation
    route = FixtureRoute()
    monkeypatch.setattr(main,'AMapRoutingProvider',lambda _:route)
    with TestClient(app) as client:
        client.post('/api/v1/demo/reset')
        day = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]
        target = day['activities'][0]['id']
        request = payload(target)
        started = client.post(f'/api/v1/trips/{DEMO_TRIP_ID}/navigation/start',json=request.model_dump(mode='json'))
        assert started.status_code == 200,started.text
        nav = started.json()['navigation_session']
        observation = NavigationObservation.model_validate({'session_id':nav['id'],'itinerary_version':1,'sequence':1,
            'observed_at':datetime.now(UTC).isoformat(),'position':{'longitude':120.11,'latitude':30.21},
            'coordinate_system':'gcj02','location_accuracy_meters':8,'remaining_distance_meters':400,
            'remaining_duration_seconds':300,'eta':(datetime.now(UTC)+timedelta(minutes=5)).isoformat(),
            'route_revision':0,'navigation_status':'navigating','source':'real_gps'})
        async def ingest():
            async with session_factory() as db:
                with pytest.raises(NavigationObservationConflictError,match='real GPS'):
                    await ingest_navigation_observation(db,observation.model_copy(update={'source':'simulation'}))
            async with session_factory() as db:
                result = await ingest_navigation_observation(db,observation)
                assert result.accepted_sequence == 1
            async with session_factory() as db:
                replay = await ingest_navigation_observation(db,observation)
                assert replay.replayed
        asyncio.run(ingest())
        refreshed = client.post(f"/api/v1/navigation-sessions/{nav['id']}/route-refresh")
        assert refreshed.status_code == 200,refreshed.text
        assert refreshed.json()['to_activity_id'] == target and refreshed.json()['route_revision'] == 1
        assert refreshed.json()['origin']['longitude'] == 120.11
        assert refreshed.json()['remaining_duration_seconds'] == 600
        assert route.calls[-1].origin_source == 'real_gps'
        replay = client.post(f'/api/v1/trips/{DEMO_TRIP_ID}/navigation/start',json=request.model_dump(mode='json'))
        assert replay.status_code == 200,replay.text
        assert replay.json()['navigation_session']['route_revision'] == 1
        assert len(route.calls) == 2
        # Querying and receiving GPS never marks the venue visited.
        read = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/execution-progress').json()
        assert read['execution']['activities'][0]['status'] == 'pending'
        arrived = client.post(f"/api/v1/trip-executions/{started.json()['execution']['id']}/actions",
            json={'action':'arrive','activity_id':target})
        assert arrived.status_code == 200
        assert client.get(f"/api/v1/navigation-sessions/{nav['id']}").json()['status'] == 'completed'
        following = client.post(f'/api/v1/trips/{DEMO_TRIP_ID}/navigation/start',
            json=payload(day['activities'][1]['id']).model_dump(mode='json'))
        assert following.status_code == 200,following.text
        assert following.json()['navigation_session']['to_activity_id'] == day['activities'][1]['id']


def test_pause_atomically_closes_navigation_and_resume_requires_fresh_start(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main,'AMapRoutingProvider',lambda _:FixtureRoute())
    with TestClient(app) as client:
        client.post('/api/v1/demo/reset')
        target = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]['activities'][0]['id']
        started = client.post(f'/api/v1/trips/{DEMO_TRIP_ID}/navigation/start',json=payload(target).model_dump(mode='json')).json()
        path = f"/api/v1/trip-executions/{started['execution']['id']}/actions"
        assert client.post(path,json={'action':'pause'}).status_code == 200
        assert client.get(f"/api/v1/navigation-sessions/{started['navigation_session']['id']}").json()['status'] == 'cancelled'
        assert client.post(f'/api/v1/trips/{DEMO_TRIP_ID}/navigation/start',json=payload(target).model_dump(mode='json')).status_code == 409
        assert client.post(path,json={'action':'resume'}).status_code == 200
        resumed = client.post(f'/api/v1/trips/{DEMO_TRIP_ID}/navigation/start',json=payload(target).model_dump(mode='json'))
        assert resumed.status_code == 200,resumed.text
        assert resumed.json()['navigation_session']['id'] != started['navigation_session']['id']
        assert resumed.json()['navigation_session']['to_activity_id'] == target


def test_cancellation_during_resume_route_does_not_revive_session():
    from app.navigation.session_service import apply_navigation_session_action
    from app.schemas import NavigationSessionActionRequest
    with TestClient(app) as client:
        client.post('/api/v1/demo/reset')
        target = client.get(f'/api/v1/trips/{DEMO_TRIP_ID}/days').json()[0]['activities'][0]['id']
        async def scenario():
            async with session_factory() as db:
                first = await start_navigation(db,DEMO_TRIP_ID,payload(target),provider=FixtureRoute())
            class Cancel(FixtureRoute):
                async def route(self, request):
                    async with session_factory() as db:
                        await apply_navigation_session_action(db,first.navigation_session.id,NavigationSessionActionRequest(action='cancel'))
                    return await super().route(request)
            async with session_factory() as db:
                with pytest.raises(NavigationStartConflictError,match='发生变化'):
                    await start_navigation(db,DEMO_TRIP_ID,payload(target),provider=Cancel())
            async with session_factory() as db:
                assert (await db.get(NavigationSession,first.navigation_session.id)).status == 'cancelled'
                assert await db.scalar(select(func.count()).select_from(NavigationSession).where(NavigationSession.trip_id == DEMO_TRIP_ID)) == 1
        asyncio.run(scenario())


@pytest.mark.parametrize('age',[121,-10])
def test_stale_or_future_location_is_rejected_before_provider(age):
    from app.navigation.current_location_start import validate_fix
    request = payload('00000000-0000-4000-8000-000000000001')
    request.origin.observed_at = datetime.now(UTC)-timedelta(seconds=age)
    with pytest.raises(NavigationStartConflictError): validate_fix(request.origin)
