"""Natural user facts reach existing condition memory before plan parsing.

These are deterministic state/provenance regressions, not real-model acceptance.
"""
from datetime import date
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope
from app.assistant_memory import MemoryUpdate, apply_memory, literal_conditions, verified_budget_amount
from app.assistant_recovery import unresolved_budget


def capture(text, env=None, history=None):
    return apply_memory(env or ContextEnvelope(), history or [], text, uuid4(),
                        literal_conditions(text), today=date(2026,11,4))[0]


@pytest.mark.parametrize('text,amount', [
    ('就是我们两个人两天总共一千五，不算车票和住宿。',150000),
    ('是我们两个人三天加起来一共一千八。',180000),
    ('是我们一家三口这两天在武汉总共一千五。',150000),
    ('三个人共两千元，酒店另算。',200000),
    ('这趟预算1千5百元。',150000),
    ('总预算2.5千元。',250000),
    ('花费控制在一万零五元以内。',1000500),
    ('总预算一万五。',1500000),
    ('市内花费一千五百二十元五角。',152050),
])
def test_confirmed_totals_keep_original_scope_and_exact_amount(text,amount):
    env = capture(text)
    budget = env.conversation_memory['slots']['budget']
    assert budget['amount_fen'] == amount
    assert budget['basis'] == 'trip_total'
    assert budget['source_quote'] in text
    assert unresolved_budget(env,[]) is None
    assert env.read_trip_id is None and env.action_target is None


def test_budget_qualifiers_and_exclusions_survive_a_later_plain_preview_request():
    first = '我们两个人11月21号到22号去南京，预算一千五左右，不含来回车票和住宿。'
    env = capture(first)
    original = env.conversation_memory['slots']['budget'].copy()
    history = [{'id':'first','user':first,'context':env.model_dump(mode='json')}]
    env = capture('按刚才说的给我看看两天安排吧。',env,history)
    assert env.conversation_memory['slots']['budget'] == original
    assert original['qualifier'] == 'approximate' and not original['hard_limit']
    assert any('不含来回车票和住宿' in item['value'] for item in env.conversation_memory['requirements'])
    assert unresolved_budget(env,history) is None


def test_approximate_budget_reaches_planner_as_reference_not_a_hard_cap():
    from app.assistant_capabilities import CapabilityDecision
    from app.assistant_operation import CreationProposal, approved_tool_decision
    env = capture('我们两个人11月21号到22号去南京，预算一千五左右，不含来回车票和住宿。')
    decision = CapabilityDecision(intent='create',reason_code='explicit_write',authorization_quote='帮我安排',
                                  creation=CreationProposal(destination='南京'))
    tool = approved_tool_decision(decision,'帮我安排',env,today=date(2026,11,4))
    assert tool.tool == 'create_trip'
    assert tool.total_budget_fen is None
    assert '一千五左右' in tool.preferences and '不含来回车票和住宿' in tool.preferences


def test_tentative_budget_releases_old_cap_and_does_not_become_an_explicit_requirement():
    env = capture('预算1500元以内。')
    env = capture('可能两千左右，暂时别定死。',env)
    assert 'budget' not in env.conversation_memory['slots']
    assert not any('两千' in item['value'] for item in env.conversation_memory['requirements'])
    assert unresolved_budget(env,[]) is None


@pytest.mark.parametrize('text', ['每个人每天五百。','人均预算五百元。','预算每天600元。','酒店预算1000元。'])
def test_known_non_total_amounts_stay_requirements_without_becoming_a_trip_total(text):
    env = capture(text)
    assert 'budget' not in env.conversation_memory['slots']
    assert any(item['source_quote'] in text for item in env.conversation_memory['requirements'])
    assert unresolved_budget(env,[]) is None


def test_withdrawal_removes_the_matching_budget_requirement_and_retains_walking():
    env = capture('晚餐人均最多70元。')
    env,_,_ = apply_memory(env,[],'爸爸连续步行不超过15分钟','walking',[
        MemoryUpdate(field='requirements',value='爸爸连续步行不超过15分钟',source_quote='爸爸连续步行不超过15分钟',scope='trip')])
    env,_,_ = apply_memory(env,[],'取消晚餐预算','withdraw',[
        MemoryUpdate(field='budget',operation='clear',source_quote='取消晚餐预算',scope='trip')])
    requirements = env.conversation_memory['requirements']
    assert not any('70元' in item['value'] for item in requirements)
    assert any('步行不超过15分钟' in item['value'] for item in requirements)


@pytest.mark.parametrize('text', ['可能两千左右，暂时别定死。','预算还没想好。','如果预算两千会怎样？',
    '朋友说预算两千。','预算1000到2000元。','预算两千美元。','八百块够吗？', '一共两个景点。','每天最多三顿。'])
def test_uncertain_reported_ranges_foreign_and_questions_never_become_hard_totals(text):
    env = capture(text)
    assert 'budget' not in env.conversation_memory['slots']
    assert env.read_trip_id is None


def test_explicit_unknown_budget_withdraws_previous_cap_and_does_not_resurrect_it():
    env = capture('预算两千元。')
    history = [{'user':'预算两千元。','context':env.model_dump(mode='json')}]
    env = capture('预算还没想好，先不设总预算。',env,history)
    env = capture('其他照旧，先给我看看。',env,history)
    assert 'budget' not in env.conversation_memory['slots']
    assert unresolved_budget(env,history) is None


def test_model_normalization_cannot_invent_amount_or_remove_person_day_basis():
    for value,source in [('2500','预算一千五'),('1500','每人每天一千五'),('1500','酒店预算一千五')]:
        assert verified_budget_amount(value,source,'trip_total') is None
    assert verified_budget_amount('1500','两天总共一千五','trip_total') == 150000


def test_family_count_dates_and_raw_destination_survive_without_any_plan_output():
    text = '我们一家三口，孩子八岁，11月21号到22号从南昌去武汉，吃饭门票交通一共一千五以内。先看看安排，不要保存。'
    env = capture(text)
    slots = env.conversation_memory['slots']
    assert slots['party_size']['value'] == 3
    assert slots['city']['value'] == '武汉'
    assert slots['start_date']['value'] == '2026-11-21'
    assert slots['duration_days']['value'] == 2
    assert slots['budget']['amount_fen'] == 150000
    assert all(slot['source_quote'] in text for slot in slots.values())
    assert env.read_trip_id is None and env.action_target is None


def test_failed_plan_can_correct_only_calendar_without_repeating_other_facts():
    initial = '我们两个人想11月11号这个周六从郑州去洛阳玩两天，看看龙门石窟、吃水席，别安排得太紧，吃饭门票交通合起来一千二以内。帮我先看看怎么安排，不用保存。'
    env = capture(initial)
    prior = env.conversation_memory['slots']
    assert prior['city']['value'] == '洛阳' and prior['party_size']['value'] == 2
    assert prior['budget']['amount_fen'] == 120000
    history = [{'user':initial,'context':env.model_dump(mode='json'),'dialogue_status':'failed'}]
    corrected = '我说错了，是11月14号那个周六，14号到15号。其他就按刚才说的，先让我看看安排。'
    env = capture(corrected,env,history)
    slots = env.conversation_memory['slots']
    assert slots['start_date']['value'] == '2026-11-14' and slots['duration_days']['value'] == 2
    assert all(slots[key] == prior[key] for key in ['city','party_size','budget'])


@pytest.mark.parametrize('text', ['南京和扬州哪个适合我们？','我从福州出发，想去西湖走走。',
    '只是想了解北京，原来的安排不变。','可能去成都玩两天，先聊聊。'])
def test_questions_origins_and_tentative_cities_do_not_replace_confirmed_destination(text):
    env,_,_=apply_memory(ContextEnvelope(),[],'目的地是厦门','old',[
        MemoryUpdate(field='city',value='厦门',source_quote='目的地是厦门',scope='trip')])
    env = capture(text,env)
    assert env.conversation_memory['slots']['city']['value'] == '厦门'


def test_explicit_destination_unknown_withdraws_previous_city_instead_of_restoring_it():
    env = capture('目的地是厦门。')
    env = capture('先别去南京，目的地还没定。',env)
    assert 'city' not in env.conversation_memory['slots']
