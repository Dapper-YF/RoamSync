"""Real isolated PostgreSQL writer; other automatic receipts are a fixture."""
import asyncio
from datetime import UTC,datetime
from sqlalchemy import select
from app.database import Trip,Activity
from app.proactive.models import TripUpdate,ProactiveTripState
from app.proactive import service
from test_proactive_updates_pg import fixture_run,candidate


def test_mixed_weather_needs_manual_adoption_even_with_auto_consent(monkeypatch):
    monkeypatch.setattr(service,'automatic_blockers',lambda *args,**kwargs:[])
    async def body(sessions,trip_id,owner,target,day_id,activities,update_id):
        revision_id,shown_hash=await candidate(sessions,trip_id,target,activities,update_id)
        async with sessions() as session:
            state=await session.scalar(select(ProactiveTripState).where(ProactiveTripState.trip_id==trip_id))
            state.policy='low_risk_auto';state.authorized_at=datetime.now(UTC)
            update=await session.get(TripUpdate,update_id)
            update.evidence={**update.evidence,'exposures':[{'activity_id':str(activities[0][0].id),'hint':'mixed_visit'}]}
            await session.commit()
            receipts={'_binding':{'revision_id':str(revision_id),'presentation_hash':shown_hash,'trip_version':1}}
            assert not await service.accept_update(session,update,1,shown_hash,automatic=True,receipts=receipts)
        async with sessions() as session:
            assert (await session.get(Trip,trip_id)).version==1
            update=await session.get(TripUpdate,update_id)
            assert update.status=='ready' and any('混合场所' in b for b in update.auto_blockers)
            assert (await session.get(Activity,activities[0][0].id)).scheduled_time==activities[0][0].scheduled_time
            assert await service.accept_update(session,update,1,shown_hash)
        async with sessions() as session:
            assert (await session.get(Trip,trip_id)).version==2
            assert (await session.get(TripUpdate,update_id)).status=='accepted'
    asyncio.run(fixture_run(body))
