import asyncio
from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.conversation_candidate.transport_edit import transport_only_request, transport_plan, explicit_day_modes


@pytest.mark.parametrize('message', ['改成公交', '请把交通改为公共交通，其他地点不变', '改成自驾吧',
    '全程公交', '改成公交，景点保持不变', '请帮我改成公交', '只把第二天改为公交，第一天不变',
    '第二天交通改成步行，其他条件、地点和顺序都不变，第一天也不变。先更新候选，不保存。'])
def test_only_mode_instruction(message):
    from app.planning_continuation import candidate_adjustment_requested
    assert transport_only_request(message)
    assert candidate_adjustment_requested(message)


@pytest.mark.parametrize('message', ['不要改成公交', '如果改成公交', '改成公交，再加一个景点', '改成公交，把渔湾换成孔望山'])
def test_mixed_or_non_authorizing_instruction(message):
    assert not transport_only_request(message)


@pytest.mark.parametrize('message,expected', [
    ('第二天改为公交', {2:'transit'}), ('第一天步行，第二天公交', {1:'walk',2:'transit'}),
    ('第二天不要改成公交', {}), ('如果第二天改成公交', {}), ('第二天交通保持不变', {}),
])
def test_daily_transport_requires_affirmative_scope(message, expected):
    assert explicit_day_modes(message, {1,2}) == expected


@pytest.mark.parametrize('daily_end',['18:00','17:00'])
@pytest.mark.parametrize('scoped', [False, True])
def test_transport_edit_keeps_all_old_stops_even_when_model_replaces_and_routes_overflow(monkeypatch,daily_end,scoped):
    from app.assistant_context import ContextEnvelope
    from app.assistant_capabilities import CapabilityDecision
    from app.drafts.contracts import Draft, DraftPlan
    from app.planning_continuation import remember_candidate_adjustment
    from app.conversation_candidate import service, repair
    from app.draft_promotion.preparation import prepare as real_prepare

    source = '请规划连云港一天行程'
    plan = DraftPlan.model_validate({'schema_version': 2, 'schedule_constraints': {
        'start_date': '2026-11-09', 'daily_start_time': '09:00', 'daily_end_time': daily_end,
        'transport_mode': 'walk'}, 'days': [{'day_index': 1, 'title': '一天', 'items': [
        {'item_ref': 'visit', 'name': '渔湾风景区', 'kind': 'visit', 'duration_minutes': 90,
         'selection_origin': 'assistant_proposal', 'duration_source': 'planning_allocation', 'source_quote': source}]}]})
    if scoped:
        second = plan.days[0].model_copy(deep=True)
        second.day_index = 2
        second.items[0].item_ref = 'second'
        plan.days.append(second)
    old = Draft(id=uuid4(), city='连云港', title='候选', day_count=len(plan.days), schema_version=2,
        version=1, status='active', saved=False, requirements='', runs=[], updated_at=datetime.now(UTC), plan=plan)
    message = '只把第二天改为公交，第一天不变' if scoped else '改成公交'
    envelope = remember_candidate_adjustment(ContextEnvelope(topic_id='test'), old, message, uuid4())
    proposed = plan.model_copy(deep=True)
    proposed.schedule_constraints.transport_mode = 'transit'
    proposed.days[0].items[0].name = '孔望山'
    decision = CapabilityDecision(intent='create', city='连云港', reason_code='explicit_write',
        authorization_quote=message, candidate_command={'action':'generate', 'source_quote':message,
        'plan':proposed.model_dump(mode='json')})

    async def resolve(value, *args, **kwargs):
        assert value.days[0].items[0].name == '渔湾风景区'
        return value

    async def prepare(draft, request, port, **kwargs):
        # Real prepared contract; no provider needed for a window-only fixture.
        fixture = draft.model_copy(deep=True)
        fixture.plan.days[0].items[0].kind = 'rest'
        result = await real_prepare(fixture, request, port)
        result.coverage.blockers.append('超出每日可用时间')
        return result

    def forbidden(*args, **kwargs):
        raise AssertionError('transport-only requests must not reduce or replace stops')

    monkeypatch.setattr(service, 'resolve_plan', resolve)
    monkeypatch.setattr(service, 'prepare', prepare)
    monkeypatch.setattr(repair, 'proposal_to_remove', forbidden)
    monkeypatch.setattr(repair, 'repair_proposals', forbidden)
    revised, prepared = asyncio.run(service.build_candidate(decision.candidate_command, decision,
        message, [{'user':source}], envelope, SimpleNamespace(service=SimpleNamespace()), old,
        today=date(2026, 10, 28)))
    if scoped:
        assert revised.plan.days[0] == old.plan.days[0]
        assert revised.plan.days[1].items == old.plan.days[1].items
        assert revised.plan.days[1].transport_mode == 'transit'
        assert revised.plan.schedule_constraints.transport_mode == 'walk'
    else:
        assert revised.plan.days == old.plan.days
        assert revised.plan.schedule_constraints.transport_mode == 'transit'
    assert old.plan.schedule_constraints.transport_mode == 'walk'
    assert prepared.change_summary == ['第2天交通改为公共交通' if scoped else '交通改为公共交通']
    assert '超出每日可用时间' in prepared.coverage.blockers
