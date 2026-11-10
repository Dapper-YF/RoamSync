"""Only one server-owned advice leaf may recover a clipped current request."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from app.assistant_capabilities import CapabilityDecision, ReadTask, answer_with_capabilities
from app.assistant_context import ContextEnvelope
from app.travel_goal_router import route_travel_goal


ORIGINAL="我想看具体地点，不要只提醒我少排一点。请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间。"
FRAGMENT="请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间"


def decision():
    return CapabilityDecision(intent="lookup", reason_code="stable_knowledge", city="泉州",
        read_tasks=[ReadTask(source_quote=FRAGMENT,city="泉州")])


def capture_leaf(monkeypatch,value,message=ORIGINAL,goal=None):
    import app.assistant_capabilities as module
    calls=[]
    async def leaf(settings,local,question,*args,**kwargs):
        calls.append((local,question,kwargs))
        return {"assistant":"保留本任务结果。","place_cards":[],"read_tools":{}},"complete"
    monkeypatch.setattr(module,"_answer_leaf",leaf)
    asyncio.run(answer_with_capabilities(None,value,message,[],ContextEnvelope(),None,None,None,
        "session","turn",goal or route_travel_goal(message)))
    return calls


def test_real_single_clipped_advice_task_receives_server_marker_and_whole_original(monkeypatch):
    calls=capture_leaf(monkeypatch,decision())
    assert len(calls)==1 and calls[0][0].intent=="direct"
    assert calls[0][1]==FRAGMENT and calls[0][2]["original_request"]==ORIGINAL
    assert calls[0][2]["single_read_task"] is True


@pytest.mark.parametrize("kind",["two_advice_tasks","sibling_fact","route","parent_fact","writer_intent",
    "writer_authorization","writer_goal","fact_goal","nonliteral_quote"])
def test_fact_write_route_multitask_and_unbound_source_never_receive_marker(monkeypatch,kind):
    value=decision();goal=route_travel_goal(ORIGINAL);message=ORIGINAL
    if kind=="two_advice_tasks":value.read_tasks.append(ReadTask(source_quote="不要只提醒我少排一点"))
    if kind=="sibling_fact":value.read_tasks.append(ReadTask(source_quote="另查天气",capabilities=["facts"],fact_kind="weather"))
    if kind=="route":value.read_tasks[0]=value.read_tasks[0].model_copy(update={"capabilities":["poi","route"]})
    if kind=="parent_fact":value=value.model_copy(update={"capabilities":["facts"]})
    if kind=="writer_intent":value=value.model_copy(update={"intent":"modify"})
    if kind=="writer_authorization":value=value.model_copy(update={"authorization_quote":"保存旅行"})
    if kind=="writer_goal":goal=goal.model_copy(update={"mutation_requested":True,"target_runtime":"planning"})
    if kind=="fact_goal":goal=goal.model_copy(update={"live_fact_likely_required":True})
    if kind=="nonliteral_quote":value.read_tasks[0]=value.read_tasks[0].model_copy(update={"source_quote":"并不在用户原话中的建议"})
    calls=capture_leaf(monkeypatch,value,message,goal)
    assert calls and not any(call[2].get("single_read_task") is True for call in calls)


def test_model_decision_cannot_supply_the_internal_marker():
    with pytest.raises(ValidationError):
        CapabilityDecision.model_validate({"intent":"direct","reason_code":"stable_knowledge","single_read_task":True})
    with pytest.raises(ValidationError):
        ReadTask.model_validate({"source_quote":FRAGMENT,"single_read_task":True})


def provider_setup(monkeypatch,payload):
    import app.companion_provider as provider
    calls=[]
    class Client:
        async def close(self):pass
    monkeypatch.setattr(provider,"get_settings",lambda:SimpleNamespace(planner_api_key=SecretStr("test"),
        planner_model="test",planner_provider="glm"))
    monkeypatch.setattr(provider,"build_model_client",lambda settings:Client())
    async def respond(*args,**kwargs):
        calls.append(kwargs)
        if callback := kwargs.get('on_content'):
            callback('{"response_text":"未经校验的占位正文。"}')
        return SimpleNamespace(status="completed",output_text=json.dumps(payload,ensure_ascii=False),
            usage=None,finish_reason="stop")
    monkeypatch.setattr(provider,"create_model_response",respond)
    monkeypatch.setattr("app.companion_facts.get_default_fact_tool",lambda:None)
    return calls


def envelope():
    return ContextEnvelope(browsing_city="泉州",conversation_memory={"version":1,
        "slots":{"city":{"value":"泉州","source_quote":"去泉州玩","message_id":"previous"}},
        "preferences":[{"value":"喜欢老街和小吃","source_quote":"喜欢老街和小吃","message_id":"previous"}],
        "requirements":[]})


class DB:
    async def commit(self):pass


def test_real_answer_with_capabilities_leaf_selects_narrow_wire_in_one_model_call(monkeypatch):
    payload={"options":[
        {"name":"西街","theme":"old_streets","role":"primary","day_index":None,"interest_quotes":["我想看具体地点"]},
        {"name":"开元寺","theme":"culture","role":"optional","day_index":None,"interest_quotes":[]},
        {"name":"金鱼巷","theme":"local_food","role":"optional","day_index":None,"interest_quotes":["不爬山"]}]}
    calls=provider_setup(monkeypatch,payload)
    bundle,status=asyncio.run(answer_with_capabilities(None,decision(),ORIGINAL,[],envelope(),None,DB(),None,
        "session","turn",route_travel_goal(ORIGINAL)))
    assert status=="complete" and len(calls)==1
    assert calls[0]["text_format"]["name"]=="adapted_place_recommendations" and "on_content" not in calls[0]
    supplied=json.loads(calls[0]["input_text"])["context"]
    assert supplied["current_message"]==FRAGMENT
    assert supplied["read_tool_context"]["task_context"]=={
        "original_request":ORIGINAL,"task_question":FRAGMENT,"single_read_task":True}
    assert "西街" in bundle["assistant"] and "金鱼巷" in bundle["assistant"]
    # Provenance is bound above to the complete original request; canonical
    # prose need not repeat the user's quote verbatim.
    assert len(bundle["companion_result"]["suggestions"])==3
    assert bundle["companion_result"]["response_text"]==bundle["assistant"]
    assert all(s["followup_question"] for s in bundle["companion_result"]["suggestions"])
    assert "不表示路线顺序" in bundle["assistant"]
    assert not any(unsafe in bundle["assistant"] for unsafe in ["都不涉及爬山","不受日晒雨淋","不吃体力","半小时到一小时能逛完"])


@pytest.mark.parametrize("extra",["另外解释开元寺的历史。","还请查明天是否下雨。","请说明这条路线是不是省力。"])
def test_one_selected_advice_quote_cannot_hide_independent_parent_questions(monkeypatch,extra):
    message=ORIGINAL+extra
    calls=provider_setup(monkeypatch,{"response_text":"仍按完整问题保留既有事实或复合回答路径。"})
    asyncio.run(answer_with_capabilities(None,decision(),message,[],envelope(),None,DB(),None,
        "session","turn",route_travel_goal(message)))
    assert len(calls)==1 and calls[0]["text_format"]["name"]=="general_knowledge_reply"


def run_selection_provider(monkeypatch,payload):
    from app.companion_provider import ModelCompanionProvider
    from app.companion_contracts import CompanionContext, InformationNeed
    from app.assistant_stream import stream_sink
    calls=provider_setup(monkeypatch,payload);events=[]
    async def run():
        token=stream_sink.set(events.append)
        try:
            return await ModelCompanionProvider().generate(CompanionContext(current_message=ORIGINAL,
                current_destination="泉州",travel_goal=route_travel_goal(ORIGINAL)),
                InformationNeed(general_knowledge_allowed=True))
        finally:stream_sink.reset(token)
    return run,calls,events


def test_redundant_null_day_envelope_is_normalized_in_the_same_call_before_stream(monkeypatch):
    payload={"options":[
        {"name":"西街","theme":"old_streets","role":"primary","day_index":None,"interest_quotes":[]},
        {"name":"金鱼巷","theme":"local_food","role":"optional","day_index":None,"interest_quotes":[]}],
        "day_index":None}
    run,calls,events=run_selection_provider(monkeypatch,payload)
    draft=asyncio.run(run())
    assert len(calls)==1 and callable(calls[0]['on_content'])
    assert events==[{"type":"answer_delta","delta":draft.response_text}]
    assert "西街" in draft.response_text and "金鱼巷" in draft.response_text


@pytest.mark.parametrize("extra",[{"day_index":1},{"day_index":False},{"day_index":"null"},
    {"day_index":None,"response_text":"全程避雨，轻松不累。"},
    {"day_index":None,"authority":"verified"},{"day_index":None,"price":0}])
def test_nonnull_or_other_selection_extras_still_fail_without_retry_or_stream(monkeypatch,extra):
    payload={"options":[
        {"name":"西街","theme":"old_streets","role":"primary","day_index":None,"interest_quotes":[]},
        {"name":"金鱼巷","theme":"local_food","role":"optional","day_index":None,"interest_quotes":[]}],**extra}
    run,calls,events=run_selection_provider(monkeypatch,payload)
    with pytest.raises(Exception):asyncio.run(run())
    assert len(calls)==1 and events==[{"type":"preview_end","state":"rejected"}]


def diagnosed_recommendation_payload():
    # Retained public developer diagnostic: six valid identities and null days,
    # but optional interest quotes repeat the FIRST user turn's preferences.
    # This is a regression fixture, not a fresh independent acceptance score.
    return {"options":[
        {"name":"西街","theme":"old_streets","role":"primary","day_index":None,
            "interest_quotes":["喜欢老街和小吃","节奏轻松一些","不爬山，留出吃饭休息时间"]},
        {"name":"金鱼巷","theme":"old_streets","role":"primary","day_index":None,"interest_quotes":["喜欢老街和小吃"]},
        {"name":"中山路历史文化街区","theme":"architecture","role":"primary","day_index":None,"interest_quotes":["喜欢老街和小吃"]},
        {"name":"开元寺","theme":"culture","role":"optional","day_index":None,"interest_quotes":["节奏轻松一些"]},
        {"name":"天后宫","theme":"culture","role":"optional","day_index":None,"interest_quotes":["节奏轻松一些"]},
        {"name":"蟳埔村","theme":"village","role":"optional","day_index":None,"interest_quotes":["喜欢老街和小吃"]}]}


def assert_diagnosed_recommendations_complete(text):
    assert all(option["name"] in text for option in diagnosed_recommendation_payload()["options"])
    assert "用餐与休息先留出时间" in text
    assert "喜欢老街和小吃" not in text and "节奏轻松一些" not in text
    assert "不表示路线顺序" in text
    assert not any(claim in text for claim in ["都不涉及爬山","不受日晒雨淋","不吃体力","半小时到一小时能逛完"])


def test_actual_diagnosed_optional_old_quotes_do_not_discard_one_valid_provider_answer(monkeypatch):
    payload=diagnosed_recommendation_payload()
    run,calls,events=run_selection_provider(monkeypatch,payload)
    draft=asyncio.run(run())
    assert len(calls)==1 and callable(calls[0]['on_content'])
    assert events==[{"type":"answer_delta","delta":draft.response_text}]
    assert len(draft.suggestions)==6
    assert_diagnosed_recommendations_complete(draft.response_text)


def test_actual_diagnosed_payload_completes_single_advice_leaf_with_current_constraint(monkeypatch):
    from app.assistant_stream import stream_sink
    payload=diagnosed_recommendation_payload();calls=provider_setup(monkeypatch,payload);events=[]
    async def run():
        sink=stream_sink.set(events.append)
        try:
            return await answer_with_capabilities(None,decision(),ORIGINAL,[],envelope(),None,DB(),None,
                "session","turn",route_travel_goal(ORIGINAL))
        finally:stream_sink.reset(sink)
    bundle,status=asyncio.run(run())
    assert status=="complete" and len(calls)==1
    assert calls[0]["text_format"]["name"]=="adapted_place_recommendations" and callable(calls[0]['on_content'])
    assert bundle["read_tools"]["tasks"][0]["status"]=="complete"
    assert bundle["read_tools"]["tasks"][0]["capabilities"]==[]
    assert len(bundle["companion_result"]["suggestions"])==6
    assert all(s["suggestion_id"].startswith("suggestion_") for s in bundle["companion_result"]["suggestions"])
    assert all(s["followup_question"] for s in bundle["companion_result"]["suggestions"])
    assert bundle["companion_result"]["response_text"]==bundle["assistant"]
    assert events==[{"type":"reset"},{"type":"answer_delta","delta":bundle["assistant"]}]
    assert_diagnosed_recommendations_complete(bundle["assistant"])
