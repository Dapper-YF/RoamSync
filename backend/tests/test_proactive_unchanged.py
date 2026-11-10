import asyncio
from copy import deepcopy
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from app.database import Activity, Trip, PlanRevision, PlanningRun
from app.proactive.models import TripUpdate
from app.proactive.routes import create_router
from app.proactive.service import finalize_pending, prepare_update, UNCHANGED_MESSAGE
from app.revision_presentation import revision_review
from test_proactive_updates_pg import fixture_run, candidate


@pytest.mark.parametrize('shape, expected', [('unchanged', 'unchanged'), ('changed', 'ready'),
    ('incomplete', 'needs_attention'), ('out_of_scope', 'needs_attention'), ('answered', 'needs_attention'),
    ('historical_ready_noop', 'needs_attention')])
def test_finalize_and_list_use_the_same_preview_outcome(shape, expected):
    async def body(sessions, trip_id, owner, target, day_id, activities, update_id):
        revision_id, _ = await candidate(sessions, trip_id, target, activities, update_id)
        async with sessions() as session:
            revision = await session.get(PlanRevision, revision_id)
            run_id = revision.planning_run_id
            run = await session.get(PlanningRun, run_id)
            run.status = 'awaiting_confirmation'
            if shape in {'unchanged', 'historical_ready_noop'}:
                snapshot = deepcopy(revision.proposed_snapshot)
                for item in snapshot['activities']:
                    activity = next(a for a, _, _ in activities if str(a.id) == item['replaces_activity_id'])
                    item['planned_start_time'] = activity.scheduled_time.isoformat()
                revision.proposed_snapshot = snapshot
                assert revision_review(revision)['complete']
                assert not revision_review(revision)['changes']
                if shape == 'historical_ready_noop':
                    (await session.get(TripUpdate, update_id)).status = 'ready'
            elif shape == 'incomplete':
                revision.before_snapshot = {}
            elif shape == 'out_of_scope':
                snapshot = deepcopy(revision.proposed_snapshot)
                unrelated = next(item for item in snapshot['activities'] if item['replaces_activity_id'] == str(activities[1][0].id))
                unrelated['planned_start_time'] = '15:00:00'
                revision.proposed_snapshot = snapshot
            elif shape == 'answered':
                run.status = 'answered'
                revision.status = 'rejected'
            await session.commit()
        await finalize_pending(sessions)
        await finalize_pending(sessions)  # Repeated reconciliation must not reopen it.
        async with sessions() as session:
            row = await session.get(TripUpdate, update_id)
            revision = await session.get(PlanRevision, revision_id)
            run = await session.get(PlanningRun, run_id)
            trip = await session.get(Trip, trip_id)
            assert trip.version == 1 and row.accepted_trip_version is None
            assert (await session.get(Activity, activities[0][0].id)).scheduled_time == activities[0][0].scheduled_time
            if shape == 'unchanged':
                assert row.status == 'unchanged' and revision.status == 'rejected' and run.status == 'answered'
                assert run.response_text == UNCHANGED_MESSAGE and run.completed_at and revision.decided_at
                with pytest.raises(ValueError):
                    await prepare_update(session, row)
            assert row.status == ('ready' if shape == 'historical_ready_noop' else expected)
        app = FastAPI(); app.include_router(create_router(sessions, lambda: owner))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            data = (await api.get(f'/api/v1/trips/{trip_id}/updates')).json()
            result = next(item for item in data['items'] if item['id'] == str(update_id))
            assert result['status'] == expected
            assert result['run_status'] == ('answered' if shape in {'unchanged', 'answered'} else 'awaiting_confirmation')
            if expected == 'needs_attention':
                assert result['auto_blockers']
                rejected = await api.post(f'/api/v1/trips/{trip_id}/updates/{update_id}/accept', json={
                    'expected_trip_version': 1, 'presentation_hash': result['presentation_hash']})
                assert rejected.status_code == 409
            if shape == 'historical_ready_noop':
                dismissed = await api.post(f'/api/v1/trips/{trip_id}/updates/{update_id}/dismiss', json={'expected_trip_version': 1})
                assert dismissed.status_code == 200
                data = (await api.get(f'/api/v1/trips/{trip_id}/updates')).json()
                assert next(item for item in data['items'] if item['id'] == str(update_id))['status'] == 'dismissed'
        async with sessions() as session:
            assert (await session.get(Trip, trip_id)).version == 1
    asyncio.run(fixture_run(body))
