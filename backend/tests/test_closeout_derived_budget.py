from uuid import uuid4
import pytest

from app.assistant_context import ContextEnvelope
from app.assistant_memory import apply_memory, literal_conditions, memory_prompt
from app.budget_evidence import derived_trip_budget


def turn(state, text):
    return apply_memory(state, [], text, uuid4(), literal_conditions(text))[0]


def prepared(rate='每人每天五百元以内'):
    return turn(ContextEnvelope(), '我们两人，玩两天，' + rate)


def test_total_has_factor_provenance_and_does_not_invent_literal_slot():
    state = prepared()
    result = memory_prompt(state)['derived_budget']
    assert result['amount_fen'] == 200000
    assert result['origin'] == 'derived'
    assert result['factors']['party_size']['value'] == 2
    assert result['factors']['duration_days']['value'] == 2
    assert result['rate']['source_quote'] == '每人每天五百元以内'
    assert 'budget' not in state.conversation_memory['slots']


@pytest.mark.parametrize('subject', ['我和妹妹想11月12日到13日去苏州','我和爸爸准备明天去苏州','我和妈妈去苏州'])
def test_family_subject_in_travel_declaration_supplies_exact_budget_factor(subject):
    state = turn(ContextEnvelope(),subject+'，玩两天，每人每天五百元以内')
    result = derived_trip_budget(state.conversation_memory)
    assert result['amount_fen'] == 200000
    assert result['factors']['party_size']['source_quote'] == subject


@pytest.mark.parametrize('subject', ['如果我和妹妹想11月12日去苏州','朋友说我和妹妹明天去苏州',
    '我和妹妹想11月12日去苏州吗','我和妹妹不去苏州','我和妹妹们想明天去苏州',
    '我和妹妹想明天去苏州但我不去','我和妹妹想了解去苏州的方式'])
def test_non_declarative_family_mentions_do_not_supply_exact_count(subject):
    state = turn(ContextEnvelope(),subject)
    assert 'party_size' not in state.conversation_memory.get('slots',{})


def test_changes_recompute_and_withdrawals_invalidate_total():
    state = turn(prepared(), '改成三人')
    assert derived_trip_budget(state.conversation_memory)['amount_fen'] == 300000
    state = turn(state, '取消同行人数')
    assert derived_trip_budget(state.conversation_memory) is None


def test_budget_withdrawal_removes_derived_total():
    state = turn(prepared(), '取消预算')
    assert derived_trip_budget(state.conversation_memory) is None


def test_undecided_budget_does_not_revive_on_later_turn():
    state = turn(prepared(), '预算还没想好')
    state = turn(state, '我喜欢摄影')
    assert derived_trip_budget(state.conversation_memory) is None


@pytest.mark.parametrize('rate', ['每人每天五百元左右', '住宿预算每天五百元', '每人每天五百美元',
    '晚餐人均最多70元', '每顿饭预算70元', '伙食预算70元', '每人每天餐费70元',
    '住宿每晚300元', '机票每人500元', '房费每天300元'])
def test_approximate_component_or_foreign_amount_is_not_total(rate):
    assert derived_trip_budget(prepared(rate).conversation_memory) is None


def test_missing_factor_or_excluded_costs_do_not_create_total():
    state = turn(ContextEnvelope(), '每人每天五百元以内')
    assert derived_trip_budget(state.conversation_memory) is None
    state = turn(prepared(), '不含住宿')
    assert derived_trip_budget(state.conversation_memory) is None


@pytest.mark.parametrize('clause', ['不要设置总预算70元', '取消预算70元', '无需设定旅行预算70元'])
def test_negated_declaration_never_authorizes_a_literal_total(clause):
    from app.assistant_memory import literal_total_budget
    assert literal_total_budget(clause) is None


@pytest.mark.parametrize('clause', ['预算不要超过70元', '总预算不能超过70元', '预算不超过70元'])
def test_negative_upper_bound_is_an_affirmative_ceiling(clause):
    from app.assistant_memory import literal_total_budget
    assert literal_total_budget(clause)[0] == 7000
