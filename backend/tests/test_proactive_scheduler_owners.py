"""An existing foreign owner cannot block the worker's scheduler tick."""
import asyncio
from unittest.mock import AsyncMock

from sqlalchemy import select
from app.proactive.models import ProactiveTripState
from app.proactive import service as module
from test_proactive_updates_pg import fixture_run


def test_scheduler_keeps_other_owner_binding_and_reconciles_pending(monkeypatch):
    claim=AsyncMock(return_value=None)
    finalize=AsyncMock()
    monkeypatch.setattr(module,'claim_check',claim)
    monkeypatch.setattr(module,'finalize_pending',finalize)
    async def outer(sessions,trip,owner,*args):
        async def inner(other_sessions,other_trip,other_owner,*other_args):
            monkeypatch.setenv('ROAMSYNC_INTEGRATION_OWNER',owner)
            await module.scheduler_tick(sessions)
            finalize.assert_awaited_once_with(sessions)
            claim.assert_awaited_once_with(sessions)
            async with sessions() as session:
                rows=dict((await session.execute(select(ProactiveTripState.trip_id,ProactiveTripState.owner_id)
                    .where(ProactiveTripState.trip_id.in_([trip,other_trip])))).all())
                assert rows=={trip:owner,other_trip:other_owner}
        await fixture_run(inner)
    asyncio.run(fixture_run(outer))
