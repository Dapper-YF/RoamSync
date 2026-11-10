"""Fixture routes and source-bound scope checks, not live map/model evidence."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.conversation_candidate.service import resolve_plan
from app.conversation_candidate.transport_edit import transport_plan
from app.drafts.contracts import Draft, DraftPlan
from app.draft_promotion.contracts import PreviewRequest
from app.draft_promotion.preparation import prepare, semantic_values, bind_hashes, valid_hashes
from app.place_content.contracts import Place, RouteResult


def itinerary():
    now = datetime.now(UTC)
    places = [Place(ref={'place_id':uuid4(), 'external_ref':{'provider_place_id':f'fixture-{i}'}},
        name=f'测试景点{i}', city='杭州', category='attraction', location={'longitude':120+i/100, 'latitude':30},
        source={'source_url':'https://fixture.invalid/place', 'fetched_at':now, 'expires_at':now+timedelta(hours=1)}) for i in range(4)]
    plan = DraftPlan.model_validate({'schema_version':2, 'schedule_constraints':{
        'start_date':'2026-12-01', 'daily_start_time':'09:00', 'daily_end_time':'18:00', 'transport_mode':'walk'},
        'days':[{'day_index':d+1, 'title':'观光', 'transport_mode':'transit' if d else None,
            'items':[{'item_ref':f'p{i}', 'kind':'visit', 'name':p.name, 'place_id':p.ref.place_id,
                'provider_place_id':p.ref.external_ref.provider_place_id, 'identity_status':'provider_confirmed',
                'duration_minutes':60, 'source_quote':f'去{p.name}'} for i,p in enumerate(places) if i//2 == d]} for d in range(2)]})
    return plan, places


def test_daily_route_uses_the_day_mode_and_return_to_global_clears_override():
    plan, places = itinerary()
    calls = []
    class Provider:
        async def get_place(self, place_id, **kwargs):
            return next(p for p in places if p.ref.place_id == place_id)
        async def query_route(self, query):
            calls.append(query.mode)
            now = datetime.now(UTC)
            return RouteResult(origin=query.origin, destination=query.destination, mode=query.mode,
                distance_meters=800, duration_seconds=600, walking_duration_seconds=120 if query.mode=='transit' else None,
                path=[query.origin,query.destination], source={'source_url':'https://fixture.invalid/route',
                    'fetched_at':now,'expires_at':now+timedelta(hours=1)})
    draft = Draft(schema_version=2, id=uuid4(), title='候选', city='杭州', day_count=2, requirements='',
        version=1, status='active', saved=False, plan=plan, runs=[], updated_at=datetime.now(UTC))
    prepared = asyncio.run(prepare(draft, PreviewRequest(expected_version=1,start_date='2026-12-01'), Provider()))
    assert not prepared.coverage.blockers
    assert calls == ['walk','transit']
    assert [a.transport_mode for a in prepared.activities] == ['walk','walk','transit','transit']
    assert [r.route.mode for r in prepared.routes] == calls
    restored = transport_plan(plan, 'walk', {2})
    assert restored.days[0] == plan.days[0]
    assert restored.days[1].transport_mode is None
    assert restored.days[1].items == plan.days[1].items
    assert plan.days[1].transport_mode == 'transit'
    whole = transport_plan(plan, 'driving')
    assert whole.schedule_constraints.transport_mode == 'driving'
    assert all(d.transport_mode is None for d in whole.days)
    # Old snapshots have no daily mode field in their fingerprint. Adding a
    # nullable decoder must not invalidate an unchanged stored preview.
    for day in prepared.day_constraints:
        day.transport_mode = None
    bind_hashes(prepared)
    assert valid_hashes(prepared)
    assert all('transport_mode' not in d for d in semantic_values(prepared)['day_constraints'])


@pytest.mark.parametrize('message,allowed', [('第二天改为公交',True),('第一天改为公交',False),('第二天不要改为公交',False)])
def test_new_day_override_cannot_borrow_another_day_or_negated_mode(message, allowed):
    plan, places = itinerary()
    class Provider:
        async def get_place(self, place_id, **kwargs): return next(p for p in places if p.ref.place_id == place_id)
    trusted = plan.model_copy(deep=True)
    trusted.days[1].transport_mode = None
    call = resolve_plan(plan, '杭州', SimpleNamespace(service=Provider()),
        [{'user':'，'.join(f'去{p.name}' for p in places)}], message, trusted_plan=trusted)
    if allowed:
        result = asyncio.run(call)
        assert result.days[1].transport_mode == 'transit'
    else:
        with pytest.raises(ValueError, match='交通没有对应'):
            asyncio.run(call)
