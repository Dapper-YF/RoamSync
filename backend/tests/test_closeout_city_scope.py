from uuid import uuid4
import pytest

from app.assistant_context import ContextEnvelope
from app.assistant_memory import MemoryUpdate, apply_memory, literal_conditions


def turn(state, text):
    return apply_memory(state, [], text, uuid4(), literal_conditions(text))[0]


def wuxi():
    state = turn(ContextEnvelope(), '目的地是无锡，住南长街附近')
    assert state.conversation_memory['slots']['city']['value'] == '无锡'
    return state


def test_city_change_drops_old_lodging_but_keeps_general_preferences():
    state = wuxi()
    state, _, _ = apply_memory(state, [], '我一直喜欢摄影', uuid4(), [
        MemoryUpdate(field='preferences', value='喜欢摄影', source_quote='我一直喜欢摄影', scope='personal')])
    state = turn(state, '改去常州吧，住文化广场附近')
    assert state.conversation_memory['slots']['city']['value'] == '常州'
    assert [r['value'] for r in state.conversation_memory['requirements']] == ['住文化广场附近']
    assert state.conversation_memory['preferences']


def test_legacy_trip_scoped_lodging_expires_on_city_change():
    state = wuxi()
    for item in state.conversation_memory['requirements']:
        item['scope'] = 'trip'
    state = turn(state, '改去常州吧')
    assert not state.conversation_memory['requirements']


def test_withdrawals_resolve_existing_facts_without_model_patch():
    state = turn(wuxi(), '预算两千以内')
    state = turn(state, '无锡不去了，日期也没定了，前面说的两千也作废')
    assert 'city' not in state.conversation_memory['slots']
    assert 'budget' not in state.conversation_memory['slots']
    assert not state.conversation_memory['requirements']
    assert state.browsing_city is None


@pytest.mark.parametrize('message', [
    '如果无锡不去了，前面说的两千也作废',
    '朋友说无锡不去了', '无锡不去了？',
    '苏州不去了', '前面说的三千也作废', '车票两千作废',
])
def test_unbound_or_non_declarative_withdrawals_keep_existing_facts(message):
    state = turn(wuxi(), '预算两千以内')
    state = turn(state, message)
    assert state.conversation_memory['slots']['city']['value'] == '无锡'
    assert state.conversation_memory['slots']['budget']['amount_fen'] == 200000


def test_compound_budget_basis_is_preserved_without_inventing_total():
    updates = literal_conditions('每个人每天五百元以内')
    assert next(u for u in updates if u.field == 'budget').budget_basis == 'per_person_per_day'
    state = turn(ContextEnvelope(), '每个人每天五百元以内')
    assert 'budget' not in state.conversation_memory['slots']
    assert any(r.get('budget_evidence', {}).get('basis') == 'per_person_per_day'
               for r in state.conversation_memory['requirements'])


def test_city_change_preserves_applicable_requirement_records():
    from app.requirements import EffectiveRequirement
    state = wuxi()
    def record(text, scope):
        return EffectiveRequirement(id=str(uuid4()), text=text,
            source={'ref': str(uuid4())}, scope=scope).model_dump(mode='json')
    state = state.model_copy(update={'requirement_records': [
        record('吃素', {'kind': 'global_preference'}),
        record('少走路', {'kind': 'topic', 'topic_id': 'test'}),
        record('住南长街附近', {'kind': 'topic', 'topic_id': 'test'}),
        record('看园林', {'kind': 'topic', 'topic_id': 'test', 'city': '无锡'}),
        record('正式旅行条件', {'kind': 'trip', 'trip_id': str(uuid4())}),
    ]})
    state = turn(state, '改去常州吧')
    assert [r['text'] for r in state.requirement_records] == ['吃素', '少走路']


@pytest.mark.parametrize('message', ['去无锡玩两天', '去无锡旅游', '去无锡待两天，住南长街附近'])
def test_subjectless_trip_declaration_captures_destination(message):
    state = turn(ContextEnvelope(), message)
    assert state.conversation_memory['slots']['city']['value'] == '无锡'
    assert state.read_trip_id is None


@pytest.mark.parametrize('message', ['去无锡玩两天合适吗？', '如果去无锡玩两天',
    '朋友说去无锡玩两天', '不要去无锡玩两天', '去无锡还是苏州旅游'])
def test_subjectless_destination_is_not_inferred_from_discussion(message):
    state = turn(ContextEnvelope(), message)
    assert 'city' not in state.conversation_memory['slots']


@pytest.mark.parametrize('message', ['那就四天吧，先讨论', '那就五百吧', '就选两人吧', '那就步行吧'])
def test_general_choice_is_not_a_destination_change(message):
    state = turn(wuxi(), message)
    assert state.conversation_memory['slots']['city']['value'] == '无锡'
    assert any('南长街' in r['source_quote'] for r in state.conversation_memory['requirements'])
