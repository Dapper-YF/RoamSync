"""Current selected-place city proof never becomes public writer authority."""
from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.assistant_context import ContextEnvelope, restore_context
from app.assistant_capabilities import CapabilityDecision, validate_decision
from app.assistant_operation import CreationProposal, approved_tool_decision


QUESTION="明天开始，一天，步行。两家店作为午餐二选一，先给候选安排，不要保存。"


def context():
    return ContextEnvelope(topic_id="selected-city-proof",browsing_city="景德镇市",
        discussing_place_ids=[uuid4(),uuid4()],conversation_memory={"version":1,"slots":{
            "start_date":{"value":"2026-10-28","source_quote":"明天开始"},
            "duration_days":{"value":1,"source_quote":"一天"}},"preferences":[],"requirements":[]})


def decision(city="景德镇市"):
    return CapabilityDecision(intent="create",reason_code="explicit_write",city=city,
        authorization_quote=QUESTION,creation=CreationProposal(destination=city))


def test_actual_date_reply_can_use_current_verified_exact_selection_city_without_city_slot():
    env=context()
    assert approved_tool_decision(decision(),QUESTION,env,today=date(2026,10,27)).reply=="想去哪个城市走走？"
    env._verified_selected_city=("景德镇市",tuple(env.discussing_place_ids))
    tool=approved_tool_decision(decision(),QUESTION,env,today=date(2026,10,27))
    assert tool.tool=="create_trip" and tool.destination=="景德镇市"
    assert tool.start_date==tool.end_date==date(2026,10,28)
    assert 'city' not in env.conversation_memory['slots']
    assert tool.tool!="plan_trip"  # existing preview adapter, not adoption


def test_proof_is_private_survives_internal_copy_and_is_cleared_on_every_restore():
    env=context();env._verified_selected_city=("景德镇市",tuple(env.discussing_place_ids))
    copied=env.model_copy(update={"prefer_flexible":True})
    assert copied._verified_selected_city==env._verified_selected_city
    assert '_verified_selected_city' not in copied.model_dump_json()
    assert '_verified_selected_city' not in ContextEnvelope.model_json_schema()['properties']
    for key in ['_verified_selected_city','verified_selected_city']:
        with pytest.raises(ValidationError):ContextEnvelope.model_validate({key:["景德镇市",[]]})
    restored,_=restore_context(copied,[])
    assert restored._verified_selected_city is None
    assert approved_tool_decision(decision(),QUESTION,restored,today=date(2026,10,27)).tool=="reply"
    reloaded=ContextEnvelope.model_validate(copied.model_dump(mode='json'))
    assert reloaded._verified_selected_city is None


@pytest.mark.parametrize("mutation",["other_city","different_ids","empty_ids","withdrawn_city","conflicting_slot","unknown_city"])
def test_unbound_conflicting_or_withdrawn_selection_proof_does_not_authorize_preview_city(mutation):
    env=context();env._verified_selected_city=("景德镇市",tuple(env.discussing_place_ids))
    target=decision()
    if mutation=="other_city":target=decision("南京市")
    if mutation=="different_ids":env=env.model_copy(update={"discussing_place_ids":[uuid4()]})
    if mutation=="empty_ids":env=env.model_copy(update={"discussing_place_ids":[]})
    if mutation=="withdrawn_city":env.conversation_memory['withdrawn']={'city':{'state':'unknown'}}
    if mutation=="conflicting_slot":env.conversation_memory['slots']['city']={'value':'南京','source_quote':'改去南京'}
    if mutation=="unknown_city":env._verified_selected_city=("未知城市",tuple(env.discussing_place_ids))
    assert approved_tool_decision(target,QUESTION,env,today=date(2026,10,27)).tool=="reply"


def test_valid_selected_proof_does_not_make_missing_or_different_dates_valid():
    env=context();env._verified_selected_city=("景德镇市",tuple(env.discussing_place_ids))
    del env.conversation_memory['slots']['start_date']
    target=decision().model_copy(update={"authorization_quote":"先给候选安排，不要保存。"})
    tool=approved_tool_decision(target,"先给候选安排，不要保存。",env,today=date(2026,10,27))
    assert tool.tool=="reply" and "出发日期" in tool.reply


def test_city_proof_cannot_mint_generation_authorization_from_a_bare_date_answer():
    env=context();env._verified_selected_city=("景德镇市",tuple(env.discussing_place_ids))
    target=decision().model_copy(update={"authorization_quote":""})
    checked=validate_decision(target,"明天开始，一天，步行。",[],env)
    assert checked.intent=="direct" and not checked.authorization_quote
