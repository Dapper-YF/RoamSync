"""The original review conversation, without model or database calls."""
from datetime import date
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope, TaskRequirements
from app.assistant_memory import apply_memory, literal_conditions, explicit_date_range
from app.budget_evidence import derived_trip_budget


@pytest.fixture(autouse=True)
def fixed_calendar(monkeypatch):
    monkeypatch.setattr('app.assistant_memory.local_today', lambda: date(2026, 11, 5))


def turn(state, message):
    return apply_memory(state, [], message, uuid4(), literal_conditions(message))[0]


def test_original_city_date_party_rate_correction_has_consistent_effective_sources():
    state = turn(ContextEnvelope(), '我们去无锡玩两天，住南长街附近，预算两千以内')
    state = turn(state, '无锡不去了，日期也没定了，前面说的两千也作废')
    assert 'city' not in state.conversation_memory['slots']
    state = turn(state, '那改成12月26到27去常州吧，我和妹妹，每个人每天五百')
    slots = state.conversation_memory['slots']
    assert {key: value['value'] for key,value in slots.items()} == {
        'city':'常州', 'start_date':'2026-12-26', 'duration_days':2, 'party_size':2}
    assert slots['duration_days']['source_quote'] == '12月26到27'
    budget = derived_trip_budget(state.conversation_memory)
    assert budget['amount_fen'] == 200000 and budget['origin'] == 'derived'
    assert budget['factors']['party_size']['source_quote'] == '我和妹妹'
    assert all('南长街' not in r['value'] for r in state.conversation_memory['requirements'])
    assert all('南长街' not in r['text'] for r in state.requirement_records)
    assert state.browsing_city == '常州' and state.read_trip_id is None


def test_literal_budget_replacement_and_rate_clear_older_typed_total():
    state = ContextEnvelope(requirements=TaskRequirements(budget_fen=100000, party_size=1))
    state = turn(state, '预算两千以内，我和妹妹')
    assert state.requirements.budget_fen == 200000
    assert state.requirements.party_size == 2
    assert state.conversation_memory['slots']['budget']['amount_fen'] == 200000
    state = turn(state, '每人每天五百，玩两天')
    assert state.requirements.budget_fen is None
    assert derived_trip_budget(state.conversation_memory)['amount_fen'] == 200000
    state = turn(state, '预算先不定了')
    assert state.requirements.budget_fen is None
    assert derived_trip_budget(state.conversation_memory) is None


@pytest.mark.parametrize('message', ['我和妹妹关系很好', '我和妹妹们', '我和几个朋友', '我和家人',
    '如果我和妹妹', '朋友说我和妹妹', '我和妹妹不去了', '我和妹妹还是哥哥', '我和妹妹？', '我和妈妈和母亲'])
def test_ambiguous_or_non_declarative_companions_are_not_a_party_count(message):
    state = turn(ContextEnvelope(), message)
    assert 'party_size' not in state.conversation_memory['slots']


@pytest.mark.parametrize('message', ['12月26到27去常州合适吗？', '如果12月26到27去常州',
    '12月26到27不去常州', '12月26到271去常州', '12月26到32去常州', '12月26到27或29去常州', '12月26到27？'])
def test_shorthand_range_does_not_parse_questions_invalid_or_alternative_dates(message):
    assert explicit_date_range(message) is None
