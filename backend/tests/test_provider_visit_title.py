import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.conversation_candidate.place_choices import PlaceChoiceRequired
from app.conversation_candidate.service import proposed_name_matches, resolve_plan
from app.drafts.contracts import DraftPlan
from app.place_content.contracts import Place, SearchResponse


def provider_place(title, provider_id, address='滨河街23号', aliases=()):
    now = datetime.now(UTC)
    return Place(
        ref={'place_id': uuid4(), 'external_ref': {'provider_place_id': provider_id}},
        name=title,
        address=address,
        aliases=list(aliases),
        category='attraction',
        city='南京市',
        location={'longitude': 118.79, 'latitude': 32.07},
        source={'source_url': 'https://fixture.invalid', 'fetched_at': now, 'expires_at': now + timedelta(hours=1)},
    )


def plan(title, quote):
    return DraftPlan.model_validate({
        'schema_version': 2,
        'schedule_constraints': {
            'start_date': '2026-12-02', 'transport_mode': 'walk',
            'daily_start_time': '09:00', 'daily_end_time': '18:00',
        },
        'days': [{'day_index': 1, 'title': '第一天', 'items': [{
            'item_ref': 'museum', 'kind': 'visit', 'name': title, 'duration_minutes': 90,
            'duration_source': 'planning_allocation', 'selection_origin': 'user_explicit', 'source_quote': quote,
        }]}],
    })


class Places:
    def __init__(self, query, *places):
        self.query = query
        self.places = places

    async def search(self, request):
        assert request.query == self.query
        return SearchResponse(items=self.places, page=1, page_size=12, status='ok')


@pytest.mark.parametrize('model_title', ['市民博物馆滨江馆区', '市民博物馆(滨江馆区)', '市民博物馆 （滨江馆区）'])
def test_provider_title_punctuation_preserves_literal_venue_and_branch(model_title):
    literal = '市民博物馆滨江馆区'
    message = '只去' + literal
    selected = provider_place('市民博物馆（滨江馆区）', 'fixture-river')
    other_branch = provider_place('市民博物馆(运河馆区)', 'fixture-canal')
    subsite = provider_place('市民博物馆(滨江馆区)西门', 'fixture-river-gate')
    port = SimpleNamespace(service=Places(literal, other_branch, subsite, selected))

    resolved = asyncio.run(resolve_plan(plan(model_title, message), '南京', port, [], message))

    assert resolved.days[0].items[0].place_id == selected.ref.place_id
    assert resolved.days[0].items[0].name == selected.name


def test_different_provider_ids_remain_ambiguous_with_equivalent_titles():
    literal = '市民博物馆滨江馆区'
    message = '只去' + literal
    a = provider_place('市民博物馆（滨江馆区）', 'fixture-east')
    b = provider_place('市民博物馆(滨江馆区)', 'fixture-west', address='滨河街88号')
    port = SimpleNamespace(service=Places(literal, a, b))

    with pytest.raises(PlaceChoiceRequired):
        asyncio.run(resolve_plan(plan(literal, message), '南京', port, [], message))


def test_provider_alias_is_authority_for_scenic_prefix_without_adopting_child():
    query = '月波园'
    source = '只去月波园'
    whole = provider_place('龙山风景名胜区-月波园', 'fixture-garden', aliases=[query])
    child = provider_place('龙山风景名胜区-月波园(出口)', 'fixture-exit')
    assert proposed_name_matches(query, whole.model_dump(), '南京', source)
    assert not proposed_name_matches(query, child.model_dump(), '南京', source)


def test_model_added_postal_qualifier_needs_actual_source_and_provider_address():
    place = provider_place('市民博物馆', 'fixture-museum')
    assert not proposed_name_matches('市民博物馆(滨河街23号)', place.model_dump(), '南京', '只去市民博物馆')
    assert not proposed_name_matches('市民博物馆(滨河街88号)', place.model_dump(), '南京', '只去市民博物馆，滨河街88号')
    assert proposed_name_matches('市民博物馆(滨河街23号)', place.model_dump(), '南京', '只去市民博物馆，滨河街23号')
