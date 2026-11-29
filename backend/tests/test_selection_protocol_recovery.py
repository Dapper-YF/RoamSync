"""Protocol faults never grant new reads, changed targets or write authority."""
import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app import assistant_capabilities as selector
from app.assistant_context import ContextEnvelope
from app.assistant_reliability import TurnDiagnostics, active_turn, error_details


BASE = {"intent": "itinerary", "capabilities": ["itinerary"],
        "reason_code": "saved_state", "itinerary_purpose": "saved_values"}
SUMMARY = {"destination": "成都", "read_coverage": {"scope_kind": "activity", "trip_version": 3}}


def exercise(monkeypatch, outputs, *, raw=None, summary=SUMMARY, hook=None, message='选中的馆原来保存了多久？'):
    calls, closed = [], []
    history = [{"user": "我选中了第三天的馆"}]
    env = ContextEnvelope(browsing_city="成都")
    async def close():
        closed.append(True)
    monkeypatch.setattr(selector, "build_model_client", lambda _: SimpleNamespace(close=close))
    async def generate(*args, **kwargs):
        calls.append(kwargs)
        if hook:
            await hook(len(calls), history, env)
        output = outputs[len(calls) - 1]
        if isinstance(output, BaseException):
            raise output
        if isinstance(output, SimpleNamespace):
            return output
        return SimpleNamespace(status="completed", output_text=output if isinstance(output, str) else json.dumps(output))
    monkeypatch.setattr(selector, "create_model_response", generate)
    turn = TurnDiagnostics("selection-recovery-test")
    async def run():
        token = active_turn.set(turn)
        try:
            return await selector.select_capabilities(SimpleNamespace(planner_model="test"),
                message, history, env, deepcopy(summary))
        finally:
            active_turn.reset(token)
    return run, calls, closed, turn


def test_extra_root_field_recovers_only_after_explicit_second_strict_output(monkeypatch):
    run, calls, closed, turn = exercise(monkeypatch, [{**BASE, "trip": {"candidate": None}}, BASE])
    result = asyncio.run(run())
    assert result.intent == "itinerary" and result.itinerary_purpose == "saved_values"
    assert len(calls) == 2 and closed == [True]
    repair = [e for e in turn.events if e["stage"] == "selection_repair"]
    assert [e["status"] for e in repair] == ["running", "completed"]
    assert "candidate" not in json.dumps(repair)
    frozen = json.loads(calls[0]["input_text"])
    assert json.loads(calls[1]["input_text"])["original_request"] == frozen


def test_read_selection_cannot_choose_old_questions_or_unused_writer_definitions(monkeypatch):
    run,calls,_,_=exercise(monkeypatch,[BASE])
    asyncio.run(run())
    request=json.loads(calls[0]['input_text'])
    assert request['recent_users']==[]
    assert request['user_source_spans'] and all(k.startswith('user_1') for k in request['user_source_spans'])
    schema=calls[0]['text_format']['schema']
    assert not set(schema['properties']) & {'candidate_command','creation','planning_draft'}
    assert 'CandidateDraftPlan' not in schema['$defs']


def test_affirmative_preview_still_receives_source_history_and_candidate_schema(monkeypatch):
    message='请生成厦门2026年11月21日的一日候选，先看方案不要保存。'
    run,calls,_,_=exercise(monkeypatch,[{'intent':'clarify','reason_code':'missing_arguments',
        'clarification':'请明确游玩窗口。'}],summary=None,message=message)
    asyncio.run(run())
    request=json.loads(calls[0]['input_text'])
    assert request['recent_users'] and 'user_0' in request['user_source_spans']
    assert 'candidate_command' in calls[0]['text_format']['schema']['properties']


def test_two_day_generation_wire_includes_schedule_invariants(monkeypatch):
    run,calls,_,_=exercise(monkeypatch,[{'intent':'clarify','reason_code':'missing_arguments',
        'clarification':'请明确目的地。'}],summary=None,
        message='帮我规划两天的连云港旅游行程，预算800，明天出发')
    asyncio.run(run())
    definitions=calls[0]['text_format']['schema']['$defs']
    days=definitions['CandidateDraftPlan']['properties']['days']
    assert days['minItems']==days['maxItems']==2
    assert [entry['allOf'][1]['properties']['day_index']['const'] for entry in days['prefixItems']]==[1,2]
    alternatives=definitions['DraftItem']['anyOf']
    assert alternatives[0]['properties']['kind']['enum']==['optional','blank_day']
    assert alternatives[1]['required']==['duration_minutes']
    assert alternatives[1]['properties']['duration_minutes']['minimum']==1
    assert alternatives[2]['required']==['start_time','end_time']


def test_read_task_only_misplaced_parser_metadata_gets_one_visible_format_repair(monkeypatch):
    known={k:v for k,v in BASE.items() if k!='capabilities'}
    known['read_tasks']=[{'source_quote':'选中的馆原来保存了多久？',
        'capabilities':['itinerary'],'itinerary_purpose':'saved_values'}]
    raw={**known,'confidence':.98,'parser':'model','parser_version':'v1'}
    run,calls,closed,_=exercise(monkeypatch,[raw,known])
    assert asyncio.run(run()).itinerary_purpose=='saved_values'
    assert len(calls)==2 and closed==[True]
    assert json.loads(calls[1]['input_text'])['invalid_selection']==raw


@pytest.mark.parametrize('extra',[
    {'budget_limit':105}, {'confidence':'high'}, {'parser':'save_now'},
    {'parser_version':'v1','memory_updates':[{'field':'city','value':'成都','source_quote':'成都'}]},
])
def test_read_task_only_unknown_or_authority_metadata_is_not_repairable(monkeypatch,extra):
    raw={k:v for k,v in BASE.items() if k!='capabilities'}
    raw['read_tasks']=[{'source_quote':'选中的馆原来保存了多久？','capabilities':['itinerary']}]
    run,calls,_,_=exercise(monkeypatch,[{**raw,**extra}])
    with pytest.raises(ValidationError):
        asyncio.run(run())
    assert len(calls)==1


@pytest.mark.parametrize("change", [
    {"intent": "modify", "authorization_quote": "请修改"},
    {"capabilities": ["itinerary", "web"]},
    {"itinerary_purpose": "original_rationale"},
    {"query": "第一天"},
    {"memory_updates": []},  # Even adding a default member is disallowed.
    {"read_tasks": [{"source_quote": "选中的馆", "capabilities": ["itinerary"]}]},
])
def test_schema_valid_repair_cannot_change_or_add_scope_conditions_or_authority(monkeypatch, change):
    run, calls, closed, turn = exercise(monkeypatch, [{**BASE, "trip": {}}, {**BASE, **change}])
    with pytest.raises(selector.CapabilityContractError, match="selection_repair_changed_decision"):
        asyncio.run(run())
    assert len(calls) == 2 and closed == [True]
    assert [e for e in turn.events if e["stage"] == "selection_repair"][-1]["status"] == "failed"


@pytest.mark.parametrize("output,summary", [
    ({**BASE, "trip": {}}, None),
    ({**BASE, "trip": {}}, {**SUMMARY, "candidate": {"draft_id": "present"}}),
    ({**BASE, "trip": {}, "intent": "create"}, SUMMARY),
    ({**BASE, "trip": {}, "intent": "direct"}, SUMMARY),
    ({**BASE, "trip": {}, "memory_updates": [{"field": "city", "value": "成都", "source_quote": "成都"}]}, SUMMARY),
    ({**BASE, "read_tasks": [{"source_quote": "选中的馆", "extra": True}]}, SUMMARY),
    ({"intent": "itinerary", "trip": {}}, SUMMARY),
    ("{invalid JSON", SUMMARY),
    (SimpleNamespace(status="incomplete", output_text=json.dumps({**BASE, "trip": {}})), SUMMARY),
    (TimeoutError(), SUMMARY),
    (RuntimeError("provider refusal"), SUMMARY),
    (asyncio.CancelledError(), SUMMARY),
])
def test_ineligible_failures_never_retry_and_always_close(monkeypatch, output, summary):
    run, calls, closed, turn = exercise(monkeypatch, [output], summary=summary)
    with pytest.raises((ValueError, RuntimeError, TimeoutError, asyncio.CancelledError)):
        asyncio.run(run())
    assert len(calls) == 1 and closed == [True]
    assert not any(e["stage"] == "selection_repair" for e in turn.events)


@pytest.mark.parametrize(('raw', 'field'), [
    (None, ''),
    ([], ''),
    ({'days': None}, 'candidate_command.plan.days'),
    ({'days': [{'day_index': 1, 'title': '第一天', 'items': None}]}, 'candidate_command.plan.days.0.items'),
    ({'days': [{'day_index': 1, 'title': '第一天', 'items': [
        {'item_ref': 'place', 'name': '园林', 'duration_minutes': 60, 'identity_status': []},
    ]}]}, 'candidate_command.plan.days.0.items.0.identity_status'),
])
def test_malformed_preview_shape_is_a_schema_failure(monkeypatch, raw, field):
    message = '请预览苏州两日行程，先不要保存。'
    if raw is not None and isinstance(raw, dict):
        raw = {'intent': 'create', 'reason_code': 'explicit_write', 'candidate_command': {
            'action': 'generate', 'source_quote': message, 'plan': {'schema_version': 2,
                'schedule_constraints': {'start_date': '2026-11-21', 'daily_start_time': '09:00',
                    'daily_end_time': '17:00', 'transport_mode': 'walk'}, **raw}}}
    run, calls, closed, turn = exercise(monkeypatch, [raw], summary=None, message=message)
    with pytest.raises(ValidationError) as raised:
        asyncio.run(run())
    detail = error_details(raised.value, 'selection')
    assert detail['category'] == 'schema_failure'
    assert field in [issue['field'] for issue in detail['validation']]
    assert len(calls) == 1 and closed == [True]
    assert not any(e['stage'] == 'selection_repair' for e in turn.events)


@pytest.mark.parametrize('finish_reason', ['length', 'sensitive', 'content_filter'])
def test_terminal_selection_keeps_provider_finish_reason(monkeypatch, finish_reason):
    run, calls, closed, _ = exercise(monkeypatch, [SimpleNamespace(status='incomplete',
        finish_reason=finish_reason, output_text='{')])
    with pytest.raises(ValueError) as raised:
        asyncio.run(run())
    detail = error_details(raised.value, 'selection')
    assert detail['category'] == 'incomplete_output'
    assert detail['finish_reason'] == finish_reason
    assert len(calls) == 1 and closed == [True]


def test_failed_second_output_is_not_ignored_or_retried_a_third_time(monkeypatch):
    run, calls, closed, _ = exercise(monkeypatch, [{**BASE, "trip": {}}, {**BASE, "trip": {}}])
    with pytest.raises(ValidationError):
        asyncio.run(run())
    assert len(calls) == 2 and closed == [True]


def test_policy_rejection_does_not_trigger_protocol_repair(monkeypatch):
    run, calls, closed, turn = exercise(monkeypatch, [BASE])
    def reject(*args):
        raise selector.CapabilityContractError("policy_rejected")
    monkeypatch.setattr(selector, "validate_decision", reject)
    with pytest.raises(selector.CapabilityContractError):
        asyncio.run(run())
    assert len(calls) == 1 and closed == [True]
    assert not any(e["stage"] == "selection_repair" for e in turn.events)


def test_context_is_frozen_before_first_call(monkeypatch):
    async def mutate(attempt, history, env):
        history[0]["user"] = "改查第一天"
        env.conversation_memory["untrusted_change"] = "南京"
    run, calls, _, _ = exercise(monkeypatch, [{**BASE, "trip": {}}, BASE], hook=mutate)
    asyncio.run(run())
    assert json.loads(calls[1]["input_text"])["original_request"] == json.loads(calls[0]["input_text"])
    assert json.loads(calls[1]["input_text"])["original_request"]["browsing_city"] == "成都"


def test_second_attempt_shares_the_remaining_turn_deadline(monkeypatch):
    async def slow(attempt, history, env):
        if attempt == 2:
            await asyncio.Event().wait()
    run, calls, closed, turn = exercise(monkeypatch, [{**BASE, "trip": {}}, BASE], hook=slow)
    turn.seconds = .5
    with pytest.raises(TimeoutError):
        asyncio.run(run())
    assert len(calls) == 2 and closed == [True]
    assert any(e["stage"] == "selection_repair" and e["status"] == "failed" for e in turn.events)


def test_selection_timeout_encloses_both_attempts_once_even_with_large_turn_budget(monkeypatch):
    async def slow(attempt, history, env):
        if attempt == 2:
            await asyncio.Event().wait()
    run, calls, closed, turn = exercise(monkeypatch, [{**BASE, "trip": {}}, BASE], hook=slow)
    original, limits = selector.bounded_call, []
    async def short_selection_budget(operation, *, stage, limit):
        limits.append((stage, limit))
        return await original(operation, stage=stage, limit=.5)
    monkeypatch.setattr(selector, "bounded_call", short_selection_budget)
    with pytest.raises(TimeoutError):
        asyncio.run(run())
    assert limits == [("selection", 30)] and turn.remaining() > 80
    assert len(calls) == 2 and closed == [True]
