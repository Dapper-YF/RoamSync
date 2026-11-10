import asyncio
from types import SimpleNamespace
import pytest
from app.conversation_candidate.windows import is_location_free_window
from app.conversation_candidate.service import resolve_plan
from app.drafts.contracts import DraftPlan


@pytest.mark.parametrize('name', ['下午茶歇', '午餐后休息', '上午自由活动', '休憩时段', '午餐与休息'])
def test_abstract_window_labels_have_no_location(name):
    assert is_location_free_window(name)


@pytest.mark.parametrize('name', ['星巴克下午茶歇', '人民公园休息', '午餐餐厅', '休息咖啡馆', '自由活动街区'])
def test_venue_qualified_labels_still_require_identity(name):
    assert not is_location_free_window(name)


@pytest.mark.parametrize('origin,quote,allowed', [
    ('user_explicit', '第二天不安排活动，整天留白', True),
    ('user_explicit', '第二天安排景点', False),
    ('user_explicit', '第二天不要留白', False),
    ('user_explicit', '第二天下午留白', False),
    ('user_explicit', '第一天整天留白', False),
    ('user_explicit', '如果第二天整天留白', False),
    ('user_explicit', '第二天休息一天', True),
    ('user_explicit', '第二天自由活动', True),
    ('user_explicit', '第二天不要安排任何活动', True),
    ('assistant_proposal', '请推荐第二天的活动', False),
])
def test_blank_day_requires_user_evidence_without_place_lookup(origin, quote, allowed):
    plan = DraftPlan.model_validate({'schema_version': 2, 'schedule_constraints': {
        'start_date': '2026-12-01', 'daily_start_time': '10:00', 'daily_end_time': '18:00', 'transport_mode': 'walk'},
        'days': [{'day_index': 1, 'title': '第一天', 'items': [{'item_ref': 'first', 'kind': 'blank_day',
            'name': '留白', 'source_quote': '第一天留白'}]},
            {'day_index': 2, 'title': '第二天', 'items': [{'item_ref': 'second', 'kind': 'blank_day',
                'name': '留白', 'source_quote': quote, 'selection_origin': origin}]}]})
    class NoPlaces:
        async def search(self, *args, **kwargs): raise AssertionError('blank day must not search')
        async def get_place(self, *args, **kwargs): raise AssertionError('blank day must not load POI')
    call = resolve_plan(plan, '成都', SimpleNamespace(service=NoPlaces()), [{'user': '第一天留白'}],
        quote, allow_suggestions=True)
    if allowed:
        result = asyncio.run(call)
        assert result.days[1].items[0].kind == 'blank_day'
    else:
        with pytest.raises(ValueError):
            asyncio.run(call)


def test_proposed_tea_break_keeps_kind_duration_and_interval_without_search():
    # A user-owned lunch provides another real scheduling entry. The proposed
    # rest must not become a visit or invoke a place provider.
    value = DraftPlan.model_validate({'schema_version': 2, 'schedule_constraints': {
        'start_date': '2026-12-01', 'daily_start_time': '10:00', 'daily_end_time': '18:00', 'transport_mode': 'walk'},
        'days': [{'day_index': 1, 'title': '休息', 'items': [
            {'item_ref': 'lunch', 'name': '午餐', 'kind': 'meal', 'duration_minutes': 60, 'source_quote': '午餐一小时'},
            {'item_ref': 'tea', 'name': '下午茶歇', 'kind': 'rest', 'duration_minutes': 30,
             'start_time': '14:00', 'end_time': '14:30', 'selection_origin': 'assistant_proposal'}]}]})
    # Isolate the window normalization from the separate no-visit-day guard by
    # retaining an optional trusted visit through a minimal provider fixture.
    from app.drafts.contracts import DraftItem
    from app.place_content.contracts import Place
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4
    now = datetime.now(UTC)
    place = Place(ref={'place_id': uuid4(), 'external_ref': {'provider_place_id': 'park'}}, name='人民公园',
        category='attraction', city='成都', location={'longitude':104, 'latitude':30},
        source={'source_url':'https://fixture.invalid', 'fetched_at':now, 'expires_at':now+timedelta(hours=1)})
    value.days[0].items.append(DraftItem(item_ref='park', name='人民公园', kind='visit', duration_minutes=60,
        place_id=place.ref.place_id, provider_place_id='park', identity_status='provider_confirmed', source_quote='去人民公园'))
    class Places:
        async def get_place(self, *args, **kwargs): return place
        async def search(self, *args, **kwargs): raise AssertionError('window must not search')
    result = asyncio.run(resolve_plan(value, '成都', SimpleNamespace(service=Places()),
        [{'user':'去人民公园，午餐一小时'}], '安排14:00到14:30茶歇',
        allow_suggestions=True, trusted_plan=value))
    tea = result.days[0].items[1]
    assert tea.kind == 'rest' and tea.duration_minutes == 30
    assert tea.start_time.hour == 14 and tea.end_time.minute == 30
    assert tea.place_id is None
