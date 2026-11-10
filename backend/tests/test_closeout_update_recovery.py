"""Owned pending-update lookup outside the latest-page limit, in isolated PG."""
import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from app.database import Trip
from app.proactive.models import TripUpdate
from app.proactive.routes import create_router
from test_proactive_updates_pg import fixture_run


def test_pending_update_is_recoverable_after_thirty_newer_updates_and_stays_owned():
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        other_id = uuid4()
        async with sessions() as session:
            original = await session.get(TripUpdate, update_id)
            original.created_at = datetime.now(UTC) - timedelta(days=2)
            for index in range(31):
                session.add(TripUpdate(trip_id=trip_id, owner_id=owner, base_trip_version=1,
                    kind='weather', fingerprint=uuid4().hex, reason='分页测试', affected=[], evidence={},
                    created_at=datetime.now(UTC)+timedelta(seconds=index)))
            # A record for another owner must never be returned by recovery ID.
            session.add(TripUpdate(id=other_id, trip_id=trip_id, owner_id='different-owner', base_trip_version=1,
                kind='weather', fingerprint=uuid4().hex, reason='私有记录', affected=[], evidence={}, created_at=datetime.now(UTC)))
            await session.commit()
        app = FastAPI(); app.include_router(create_router(sessions, lambda: owner))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            base = f'/api/v1/trips/{trip_id}/updates'
            first = await api.get(base)
            assert first.status_code == 200
            assert len(first.json()['items']) == 30
            assert str(update_id) not in {item['id'] for item in first.json()['items']}
            recovered = await api.get(base, params={'pending_update_id':str(update_id)})
            assert recovered.status_code == 200
            assert len(recovered.json()['items']) == 31
            assert str(update_id) in {item['id'] for item in recovered.json()['items']}
            assert recovered.json()['pending_lookup'] == {'id':str(update_id),'status':'found'}
            assert first.json()['pending_lookup'] is None
            for hidden in (other_id, uuid4()):
                result = await api.get(base, params={'pending_update_id':str(hidden)})
                assert result.status_code == 200 and len(result.json()['items']) == 30
                assert str(hidden) not in {item['id'] for item in result.json()['items']}
                assert result.json()['pending_lookup'] == {'id':str(hidden),'status':'not_found'}
            # Both optimistic versions and explicit scope consent are mandatory.
            policy = {'policy':'low_risk_auto','expected_trip_version':1,'expected_policy_version':1,'confirm_scope':False}
            assert (await api.put(base+'/policy', json=policy)).status_code == 409
            allowed = await api.put(base+'/policy', json={**policy,'confirm_scope':True})
            assert allowed.status_code == 200 and allowed.json()['policy_version'] == 2
            assert (await api.put(base+'/policy', json={**policy,'confirm_scope':True})).status_code == 409
            current = (await api.get(base)).json()
            assert current['policy'] == 'low_risk_auto' and current['authorized_at']
            closed = await api.put(base+'/policy', json={**policy,'policy':'suggest','expected_policy_version':2})
            assert closed.status_code == 200
            assert (await api.get(base)).json()['authorized_at'] is None
        async with sessions() as session:
            assert (await session.scalar(select(Trip.version).where(Trip.id == trip_id))) == 1
    asyncio.run(fixture_run(body))
