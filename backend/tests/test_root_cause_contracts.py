import asyncio
from datetime import date, time
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope, capture_effective_requirements, capture_requirements
from app.assistant_memory import apply_memory, literal_conditions
from app.conversation_candidate.commands import CandidateCommand
from app.conversation_candidate.edit_scope import candidate_edit
from app.planning_continuation import generation_authorization, remember_candidate_adjustment
from app.requirements import add_requirement, project_requirements, revoke_requirement
from test_closeout_window_edit import change, example


def capture(state, message):
    mid = uuid4()
    state, _, _ = apply_memory(state, [], message, mid, literal_conditions(message), today=date(2026, 11, 9))
    # Exercise the legacy projection too, since older clients still use it.
    return capture_effective_requirements(capture_requirements(state, message), message, message_id=mid)


@pytest.mark.parametrize('message', [
    '交通预算450元，总预算2800元，住宿预算900元，第二天预算600元',
    '第二天预算600元，住宿预算900元，总预算2800元，交通预算450元',
])
def test_independent_budget_dimensions_survive_order_and_targeted_withdrawal(message):
    state = capture(ContextEnvelope(), message)
    assert state.requirements.budget_fen == 280000
    assert state.conversation_memory['slots']['budget']['amount_fen'] == 280000
    effective = project_requirements(state.requirement_records, topic_id=state.topic_id, day_index=2)
    assert {(r['key'], r['scope']['day_index']): r['value'] for r in effective} == {
        ('budget_fen', None): 280000, ('budget_fen', 2): 60000,
        ('budget_component:lodging', None): 90000, ('budget_component:transport', None): 45000}
    state = capture(state, '请不要取消住宿预算')
    assert any(r['key'] == 'budget_component:lodging' and r['status'] == 'active' for r in state.requirement_records)
    state = capture(state, '撤销酒店预算')
    effective = project_requirements(state.requirement_records, topic_id=state.topic_id, day_index=2)
    assert {(r['key'], r['scope']['day_index']): r['value'] for r in effective} == {
        ('budget_fen', None): 280000, ('budget_fen', 2): 60000, ('budget_component:transport', None): 45000}
    assert state.requirements.budget_fen == 280000
    assert not any(r.get('budget_evidence', {}).get('component') == 'lodging'
                   for r in state.conversation_memory['requirements'])


@pytest.mark.parametrize('text,key', [
    ('午饭预算最多70元', 'budget_component:lunch'),
    ('每人预算600元', 'budget_rate:per_person'),
    ('第二天预算600元', 'budget_fen'),
])
def test_local_or_per_person_amount_cannot_become_trip_cap_even_in_historical_record(text, key):
    state = capture(ContextEnvelope(), text)
    assert not state.requirements or state.requirements.budget_fen is None
    assert 'budget' not in state.conversation_memory.get('slots', {})
    assert [r['key'] for r in state.requirement_records] == [key]
    if key == 'budget_fen':
        assert state.requirement_records[0]['scope']['day_index'] == 2
        assert not project_requirements(state.requirement_records, topic_id=state.topic_id, day_index=1)
    historical = [{**state.requirement_records[0], 'key': 'budget_fen'}]
    assert [r['key'] for r in project_requirements(historical, topic_id=state.topic_id, day_index=2)] == [key]


def test_rate_replacement_recomputes_one_total_and_retires_old_total_condition():
    from app.budget_evidence import derived_trip_budget
    state = capture(ContextEnvelope(), '我们两人，玩两天，总预算3000元')
    state = capture(state, '每人每天500元以内')
    state = capture(state, '每人每天650元以内')
    assert derived_trip_budget(state.conversation_memory)['amount_fen'] == 260000
    assert state.requirements.budget_fen is None
    assert [(r['key'], r['value']) for r in project_requirements(state.requirement_records, topic_id=state.topic_id)] == [
        ('budget_rate:per_person_per_day', 65000)]


def test_time_and_mode_in_different_days_do_not_share_their_write_scope():
    old, provider, source = example()
    message = '第一天交通改为公交，第二天改成11点开始，暂不提交这版安排。'
    revised, _ = asyncio.run(change(old, provider, [{'user': source}], message))
    assert revised.plan.days[0].transport_mode == 'transit'
    assert revised.plan.days[0].start_time == old.plan.days[0].start_time
    assert revised.plan.days[1].transport_mode == old.plan.days[1].transport_mode
    assert revised.plan.days[1].start_time == time(11)
    for before, after in zip(old.plan.days, revised.plan.days):
        assert [item.place_id for item in before.items] == [item.place_id for item in after.items]

    conflict = message + '第一天交通保持不变。'
    with pytest.raises(ValueError, match='同时要求改交通和保持不变'):
        asyncio.run(change(old, provider, [{'user': source}], conflict))


@pytest.mark.parametrize('control', ['暂不提交本次修改', '目前不要采用这份方案', '请不要保存这个候选', '我想先看看怎么安排'])
def test_version_bound_time_edit_and_preparation_agree_with_save_controls(control):
    old, provider, source = example()
    message = f'{control}。第二天改成11点开始，第二天地点和顺序不变。'
    edit = candidate_edit(message)
    assert edit.requested and edit.window_only and edit.days(message, {1, 2}) == {2}
    envelope = remember_candidate_adjustment(ContextEnvelope(topic_id='scope'), old, message, uuid4())
    assert envelope.conversation_memory['pending_generation']['draft_version'] == old.version
    with pytest.raises(ValueError):
        generation_authorization(CandidateCommand(action='adopt', source_quote=message), message, envelope, [])
    revised, _ = asyncio.run(change(old, provider, [{'user': source}], message))
    assert revised.plan.days[0] == old.plan.days[0]
    assert revised.plan.days[1].start_time == time(11)
    assert [item.place_id for item in revised.plan.days[1].items] == [item.place_id for item in old.plan.days[1].items]


def test_same_id_revocation_and_legacy_duplicate_stay_inactive_in_candidate():
    from app.draft_requirement_bridge import merge_candidate_requirements
    old, _, _ = example()
    topic_scope = {'kind': 'topic', 'topic_id': 'audit', 'city': old.city}
    draft_scope = {'kind': 'draft', 'draft_id': str(old.id), 'city': old.city}
    topic_records = add_requirement([], text='希望慢游', scope=topic_scope, source_ref='user-message', key='pace', value='relaxed')
    record = topic_records[0]
    old.requirement_records = add_requirement([], text='希望慢游', scope=draft_scope,
        source_ref=f'draft:{old.id}:create', key='pace', value='relaxed')
    envelope = ContextEnvelope(topic_id='audit', requirement_records=topic_records)
    old.requirement_records = merge_candidate_requirements(old, envelope)
    revoked = revoke_requirement(topic_records, record['id'])
    records = merge_candidate_requirements(old, envelope.model_copy(update={'requirement_records': revoked}))
    assert not project_requirements(records, draft_id=str(old.id), city=old.city, day_index=2)
    assert any(r['id'] == record['id'] and r['status'] == 'revoked' for r in records)
