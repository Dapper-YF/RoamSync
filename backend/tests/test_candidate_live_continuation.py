"""Regressions captured from the isolated Suzhou browser conversation."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.companion_state import destination_from_text
from app.conversation_candidate.service import resolve_plan, bind_verified_budget
from app.conversation_candidate.place_choices import PlaceChoiceRequired
from app.place_content.contracts import Place, SearchResponse
from app.place_content.provider import normalize_poi
from test_candidate_input_authority import plan


@pytest.mark.parametrize('reference', ['刚才的', '之前的', '原来的', '上述', '这个'])
def test_plan_reference_is_not_a_new_destination(reference):
    assert destination_from_text(f'请继续生成{reference}两天方案', planning_authorized=True) is None
    assert destination_from_text('请生成苏州两天方案', planning_authorized=True) == '苏州'


@pytest.mark.parametrize('proposed', [True, False])
def test_search_venue_can_be_selected_only_under_delegated_proposal(proposed):
    now = datetime.now(UTC)
    venue = Place(ref={'place_id': uuid4(), 'external_ref': {'provider_place_id': 'fixture'}},
        name='平江路', city='苏州市', category='attraction', address='白塔东路65号',
        location={'longitude': 120.63, 'latitude': 31.32},
        source={'source_url': 'https://fixture.invalid', 'fetched_at': now, 'expires_at': now + timedelta(hours=1)})
    class Places:
        async def search(self, query):
            return SearchResponse(items=[venue], page=1, page_size=12, status='ok')
    message = '请规划苏州两天' if proposed else '请安排平江路历史街区'
    value = plan({'item_ref': 'street', 'name': '平江路历史街区', 'duration_minutes': 90,
        'selection_origin': 'assistant_proposal' if proposed else 'user_explicit',
        'source_quote': message})
    call = resolve_plan(value, '苏州', SimpleNamespace(service=Places()), [], message, allow_suggestions=True)
    if proposed:
        result = asyncio.run(call)
        assert result.days[0].items[0].name == '平江路'
        assert result.days[0].items[0].place_id == venue.ref.place_id
    else:
        with pytest.raises(PlaceChoiceRequired):
            asyncio.run(call)


@pytest.mark.parametrize('provider_type,category', [
    ('科教文化服务;博物馆;博物馆', 'attraction'),
    ('科教文化服务;美术馆;美术馆', 'attraction'),
    ('科教文化服务;学校;大学', 'other'),
    ('交通设施服务;公交车站;公交车站相关', 'other'),
    ('购物服务;购物相关场所;购物相关场所', 'other'),
])
def test_cultural_venue_category_does_not_include_bus_stops_or_shops(provider_type, category):
    place = normalize_poi({'id': 'fixture', 'name': '苏州博物馆', 'cityname': '苏州市',
        'typecode': '140100', 'type': provider_type, 'location': '120.63,31.32'})
    assert place.category == category


@pytest.mark.parametrize('model_total,model_daily', [(None,None), (2000,2000), (400000,200000), (200000,100000)])
def test_new_plan_uses_verified_total_without_inventing_a_daily_limit(model_total, model_daily):
    original = plan({'item_ref':'park', 'name':'园林', 'duration_minutes':90})
    original.days.append(original.days[0].model_copy(update={'day_index':2}))
    original.schedule_constraints.total_budget_fen = model_total
    original.schedule_constraints.daily_budget_fen = model_daily
    bound = bind_verified_budget(original, 200000)
    assert bound.schedule_constraints.total_budget_fen == 200000
    assert bound.schedule_constraints.daily_budget_fen == (100000 if model_daily == 100000 else None)
    assert bound.days == original.days
    assert original.schedule_constraints.total_budget_fen == model_total
    # No verified hard total means model metadata cannot introduce one.
    no_cap = bind_verified_budget(original, None)
    assert no_cap.schedule_constraints.total_budget_fen is None
    assert no_cap.schedule_constraints.daily_budget_fen is None
