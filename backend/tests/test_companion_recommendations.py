"""Adaptation requests retain concrete choices without model-authored fit claims."""
import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr,ValidationError

from app.companion_contracts import CompanionContext,InformationNeed
from app.companion_recommendations import (RecommendationSelection,recommendation_scope,render_recommendations)
from app.travel_goal_router import route_travel_goal


def context(message="请推荐泉州三处具体地点，不爬山，喜欢老街和小吃，节奏轻松。",destination="泉州",**kwargs):
    return CompanionContext(current_message=message,current_destination=destination,
        travel_goal=route_travel_goal(message),**kwargs)


def selection(**changes):
    value={"options":[
        {"name":"西街","theme":"old_streets","role":"primary","day_index":None,"interest_quotes":["老街"]},
        {"name":"开元寺","theme":"culture","role":"optional","day_index":None,"interest_quotes":[]},
        {"name":"中山路","theme":"architecture","role":"optional","day_index":None,"interest_quotes":["小吃"]}]}
    value.update(changes)
    return value


def test_adaptation_recommendation_retains_concrete_names_and_stated_quantity():
    ctx=context();scope=recommendation_scope(ctx)
    assert scope["count"]==3 and scope["days"] is None
    draft=render_recommendations(RecommendationSelection.model_validate(selection()),ctx,scope)
    assert all(name in draft.response_text for name in ["西街","开元寺","中山路"])
    assert "尚未核实" in draft.response_text and "不能据此保证省力或避雨" in draft.response_text
    assert len(draft.suggestions)==3 and all(item.followup_question for item in draft.suggestions)
    assert not draft.evidence_refs
    from app.companion_answer_reliability import control_draft
    controlled,issues=control_draft(draft,ctx.current_message,ctx.assistant_context)
    assert controlled.response_text==draft.response_text and not issues


@pytest.mark.parametrize("message",[
    "你好", "泉州的开元寺有什么历史？", "我喜欢慢旅行", "成都有什么小吃？", "刚才那条路只有20分钟来得及吗？",
    "不爬山的话，请推荐三个地方，另外介绍它们的历史", "请推荐九处轻松游览的具体地点",
    "请介绍泉州的骑楼能否遮雨，并推荐轻松路线", "不要推荐地点，只解释为什么这条路线适合老人",
    "这次不用推荐地点，先谈谈轻松旅行的含义",
])
def test_ordinary_chat_compound_facts_and_out_of_scope_quantity_keep_normal_answer(message):
    assert recommendation_scope(context(message)) is None


@pytest.mark.parametrize("destination",["泉州","扬州","天水","延吉","洛阳"])
def test_scope_has_no_development_city_catalogue(destination):
    assert recommendation_scope(context(f"推荐{destination}三处具体地点，节奏轻松。",destination))["count"]==3


@pytest.mark.parametrize("field,value",[("summary","都在平地上"),("route","走路不多"),("shelter",True),("authority","verified")])
def test_internal_wire_has_no_free_fit_assertion_channel(field,value):
    payload=selection();payload["options"][0][field]=value
    with pytest.raises(ValidationError):RecommendationSelection.model_validate(payload)


@pytest.mark.parametrize("mutation",["claim_name","quantity","duplicate","invented_interest","unrequested_days"])
def test_unsafe_representation_is_rejected_without_rewriting_recommendation(mutation):
    payload=selection();ctx=context();scope=recommendation_scope(ctx)
    if mutation=="claim_name":payload["options"][0]["name"]="西街全程平地"
    if mutation=="quantity":payload["options"].pop()
    if mutation=="duplicate":payload["options"][1]["name"]="西街"
    if mutation=="invented_interest":payload["options"][1]["interest_quotes"]=["喜欢登山"]
    if mutation=="unrequested_days":payload["options"][0]["day_index"]=1
    with pytest.raises(ValueError):render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)


def test_exact_day_count_and_elastic_day_range_are_preserved():
    ctx=context("泉州三天怎么玩？不爬山，想看老街，推荐具体地点。")
    scope=recommendation_scope(ctx);assert scope["days"]==3
    payload=selection()
    for day,option in enumerate(payload["options"],1):option.update(day_index=day,role="primary",interest_quotes=[])
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)
    assert all(f"第{day}天" in draft.response_text for day in (1,2,3))
    payload["options"][2]["day_index"]=2
    with pytest.raises(ValueError,match="day_groups"):render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)
    ranged=context("想去泉州玩两三天，轻松一些，先推荐具体地点和大概怎么分配。")
    assert recommendation_scope(ranged)["ranged_days"] and recommendation_scope(ranged)["days"] is None


def test_all_server_theme_angles_survive_the_same_final_control_as_streamed_text():
    from app.companion_recommendations import ANGLES
    from app.companion_answer_reliability import control_draft
    ctx=context("泉州想轻松逛，先推荐具体地点再取舍。")
    payload={"options":[{"name":f"地点{number}","theme":theme,"role":"primary" if number==0 else "optional",
        "day_index":None,"interest_quotes":[]} for number,theme in enumerate(ANGLES)]}
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,recommendation_scope(ctx))
    controlled,issues=control_draft(draft,ctx.current_message,ctx.assistant_context)
    assert controlled.response_text==draft.response_text and not issues


def run_provider(monkeypatch,ctx,payload,*,failure=None):
    import app.companion_provider as module
    from app.assistant_stream import stream_sink
    calls=[];events=[]
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,"get_settings",lambda:SimpleNamespace(planner_api_key=SecretStr("test"),planner_model="test",planner_provider="glm"))
    monkeypatch.setattr(module,"build_model_client",lambda settings:Client())
    async def respond(*args,**kwargs):
        calls.append(kwargs)
        if failure:raise failure
        return SimpleNamespace(status="completed",output_text=json.dumps(payload,ensure_ascii=False),usage=None,finish_reason="stop")
    monkeypatch.setattr(module,"create_model_response",respond)
    async def run():
        token=stream_sink.set(events.append)
        try:return await module.ModelCompanionProvider().generate(ctx,InformationNeed(general_knowledge_allowed=True))
        finally:stream_sink.reset(token)
    return run,calls,events


def test_same_provider_call_emits_only_the_validated_server_projection(monkeypatch):
    ctx=context();run,calls,events=run_provider(monkeypatch,ctx,selection())
    draft=asyncio.run(run())
    assert len(calls)==1 and calls[0]["text_format"]["name"]=="adapted_place_recommendations"
    assert "on_content" not in calls[0]
    assert events==[{"type":"answer_delta","delta":draft.response_text}]


def test_invalid_recommendation_does_not_retry_or_stream_unverified_claim(monkeypatch):
    payload=selection();payload["options"][0]["name"]="西街都在平地"
    run,calls,events=run_provider(monkeypatch,context(),payload)
    with pytest.raises(Exception):asyncio.run(run())
    assert len(calls)==1 and events==[]


@pytest.mark.parametrize("message",[
    "我从南昌出发，预算800元，推荐几个轻松的城市比较，不要保存。",
    "节奏轻松，总预算800元，请把交通住宿餐饮游玩费用拆分并合计。",
])
def test_budget_comparison_and_allocation_take_precedence_without_early_model_stream(monkeypatch,message):
    ctx=context(message)
    run,calls,events=run_provider(monkeypatch,ctx,{"response_text":"待核实费用。"})
    asyncio.run(run())
    assert len(calls)==1 and calls[0]["text_format"]["name"]=="general_knowledge_reply"
    assert "on_content" not in calls[0]


def test_normal_chat_retains_its_free_prose_and_streaming(monkeypatch):
    ctx=context("成都有什么小吃？",destination="成都")
    run,calls,_=run_provider(monkeypatch,ctx,{"response_text":"可以聊聊蛋烘糕。"})
    assert asyncio.run(run()).response_text=="可以聊聊蛋烘糕。"
    assert calls[0]["text_format"]["name"]=="general_knowledge_reply" and "on_content" in calls[0]


def test_original_direct_question_container_is_not_mistaken_for_a_split_task():
    text="我想去泉州玩两三天，喜欢老街和小吃，节奏轻松一些。先推荐值得去的地方和大概怎么分配，不用创建或保存旅行。"
    ctx=context(text,read_tool_context={"task_context":{"original_request":text,"task_question":text}})
    scope=recommendation_scope(ctx)
    assert scope and scope["ranged_days"] and scope["days"] is None
    split=ctx.model_copy(update={"read_tool_context":{"task_context":{
        "original_request":text+"另外解释开元寺的历史。","task_question":text}}})
    assert recommendation_scope(split) is None
    incomplete=ctx.model_copy(update={"read_tool_context":{"task_context":{"original_request":text}}})
    assert recommendation_scope(incomplete) is None


def test_real_first_turn_direct_entry_resolves_server_memory_city_before_structured_answer(monkeypatch):
    import app.companion_provider as module
    from app.companion_runtime import CompanionRuntime
    text="我想去泉州玩两三天，喜欢老街和小吃，节奏轻松一些。先推荐值得去的地方和大概怎么分配，不用创建或保存旅行。"
    # Like run_companion's real direct entry: Runtime creates the context with
    # no current_destination; graph resolution must obtain it from explicit
    # server memory, while task_context describes the complete original turn.
    envelope={"version":"assistant-context-v1","topic_id":"regression-direct-first",
        "surface":"assistant","prefer_flexible":True,"read_trip_id":None,"action_target":None,
        "browsing_city":"泉州","conversation_memory":{"version":1,
            "slots":{"city":{"value":"泉州","source_quote":"我想去泉州玩两三天","message_id":"first"}},
            "preferences":[{"value":"喜欢老街和小吃","source_quote":"喜欢老街和小吃","message_id":"first"}],
            "requirements":[{"value":"节奏轻松一些","source_quote":"节奏轻松一些","message_id":"first"}]}}
    ctx=context(text)
    payload=selection()
    _,calls,_=run_provider(monkeypatch,ctx,payload)
    class Reader:
        async def load(self,context,need):return context
    async def run():
        runtime=CompanionRuntime(Reader(),module.ModelCompanionProvider(),
            approved_need=InformationNeed(general_knowledge_allowed=True,preferences_required=True))
        return await runtime.run(session_id="regression",turn_id="first",message=text,
            goal=route_travel_goal(text),messages=[],assistant_context=envelope,
            read_tool_context={"task_context":{"original_request":text,"task_question":text}})
    result=asyncio.run(run())
    assert len(calls)==1 and calls[0]["text_format"]["name"]=="adapted_place_recommendations"
    supplied=json.loads(calls[0]["input_text"])["context"]
    assert supplied["current_destination"]=="泉州" and result.conversation_destination=="泉州"
    assert all(name in result.response_text for name in ["西街","开元寺","中山路"])
    assert "不能据此保证省力或避雨" in result.response_text
    assert all(claim not in result.response_text for claim in ["最省力","离得不远","走路不多","都在平地"])
