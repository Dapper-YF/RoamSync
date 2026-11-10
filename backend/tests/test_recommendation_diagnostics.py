"""Fixed recommendation rejection identifiers survive without model text."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

from app.assistant_reliability import (RECOMMENDATION_CONTRACT_CODES, TurnDiagnostics, active_turn,
    error_details)


@pytest.mark.parametrize("code", sorted(RECOMMENDATION_CONTRACT_CODES))
def test_exact_fixed_recommendation_rejection_is_visible_through_wrapper(code):
    try:
        try:raise ValueError(code)
        except ValueError as cause:raise RuntimeError("private outer body https://secret.invalid/token") from cause
    except RuntimeError as exc:
        detail=error_details(exc)
    assert detail["contract_code"]==code and detail["category"]=="contract_failure"
    assert detail["exception_chain"]==["RuntimeError","ValueError"]
    assert "private" not in json.dumps(detail) and "secret.invalid" not in json.dumps(detail)


@pytest.mark.parametrize("text", ["private provider response", "recommendation_unrequested_day_count: secret",
    " recommendation_unrequested_day_count", "recommendation_not_a_registered_code"])
def test_unknown_or_partial_messages_are_not_projected(text):
    detail=error_details(ValueError(text))
    assert "contract_code" not in detail and text not in json.dumps(detail)


def test_validation_inputs_are_not_exposed_by_contract_diagnostics():
    class Payload(BaseModel):
        model_config=ConfigDict(extra="forbid")
        options:list
    try:Payload.model_validate({"options":[],"day_index":"private model response"})
    except ValidationError as exc:detail=error_details(exc)
    assert detail["validation"]==[{"field":"day_index","type":"extra_forbidden"}]
    assert "contract_code" not in detail and "private model response" not in json.dumps(detail)


@pytest.mark.parametrize('reason,code', [
    ('days must be consecutive relative day_index values starting at 1','plan_day_sequence'),
    ('v2 item_ref must be present and globally unique','plan_item_refs'),
    ('scheduled v2 items require a duration or explicit interval','plan_missing_duration'),
    ('private provider response',None),
])
def test_plan_validation_reason_is_allowlisted_without_input(reason,code):
    error=ValidationError.from_exception_data('CandidateDecision',[
        {'type':'value_error','loc':('candidate_command','plan'),
         'input':{'private':'secret itinerary'},'ctx':{'error':ValueError(reason)}}])
    detail=error_details(error,'selection')
    assert detail['validation'][0].get('contract_code')==code
    assert 'private' not in json.dumps(detail) and 'secret itinerary' not in json.dumps(detail)


def test_summary_and_log_only_keep_the_known_rejection_identifier(caplog):
    turn=TurnDiagnostics("public-developer-diagnostic")
    turn.failure("answer",ValueError("recommendation_unrequested_day_count"))
    failure=turn.summary("failed")["events"][-1]
    assert failure["contract_code"]=="recommendation_unrequested_day_count"
    assert failure["category"]=="contract_failure" and "contract_code" in caplog.text


def test_real_provider_rejection_records_code_without_retry_or_visible_model_body(monkeypatch):
    import app.companion_provider as module
    from app.assistant_stream import stream_sink
    from app.companion_contracts import CompanionContext, InformationNeed
    from app.travel_goal_router import route_travel_goal
    calls=[];events=[];turn=TurnDiagnostics("synthetic-known-invariant")
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,"get_settings",lambda:SimpleNamespace(planner_api_key=SecretStr("test"),
        planner_model="test",planner_provider="glm"))
    monkeypatch.setattr(module,"build_model_client",lambda settings:Client())
    async def respond(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="completed",output_text=json.dumps({"options":[
            {"name":"西街","theme":"old_streets","role":"primary","day_index":1,"interest_quotes":[]}]}),
            usage=None,finish_reason="stop")
    monkeypatch.setattr(module,"create_model_response",respond)
    async def run():
        token=active_turn.set(turn);sink=stream_sink.set(events.append)
        try:
            with pytest.raises(Exception):
                await module.ModelCompanionProvider().generate(CompanionContext(
                    current_message="泉州推荐具体地点，不爬山。",current_destination="泉州",
                    travel_goal=route_travel_goal("泉州推荐具体地点，不爬山。")),
                    InformationNeed(general_knowledge_allowed=True))
        finally:stream_sink.reset(sink);active_turn.reset(token)
    asyncio.run(run())
    assert len(calls)==turn.answer_attempts==1 and events==[{"type":"preview_end","state":"rejected"}]
    assert any(event.get("contract_code")=="recommendation_unrequested_day_count" for event in turn.events)
    serialized=json.dumps(turn.summary("failed"),ensure_ascii=False)
    assert "西街" not in serialized and "old_streets" not in serialized
