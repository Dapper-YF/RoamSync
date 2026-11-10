"""Adaptation requests retain concrete choices without model-authored fit claims."""
import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr,ValidationError

from app.companion_contracts import CompanionContext,InformationNeed
from app.companion_recommendations import (RecommendationSelection,recommendation_scope,render_recommendations,selection_instructions)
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
    assert "连续遮雨" not in draft.response_text and "呼应你提到的" not in draft.response_text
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


@pytest.mark.parametrize("mutation",["claim_name","quantity","duplicate","unrequested_days"])
def test_unsafe_representation_is_rejected_without_rewriting_recommendation(mutation):
    payload=selection();ctx=context();scope=recommendation_scope(ctx)
    if mutation=="claim_name":payload["options"][0]["name"]="西街全程平地"
    if mutation=="quantity":payload["options"].pop()
    if mutation=="duplicate":payload["options"][1]["name"]="西街"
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
    assert recommendation_scope(ranged)["ranged_days"] and recommendation_scope(ranged)["days"]==2 and recommendation_scope(ranged)["range_end"]==3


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
        if callback := kwargs.get('on_content'):
            callback('{"response_text":"未经校验的占位正文。"}')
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
    assert callable(calls[0]['on_content'])
    assert events==[{"type":"answer_delta","delta":draft.response_text}]


def test_invalid_recommendation_does_not_retry_or_stream_unverified_claim(monkeypatch):
    payload=selection();payload["options"][0]["name"]="西街都在平地"
    run,calls,events=run_provider(monkeypatch,context(),payload)
    with pytest.raises(Exception):asyncio.run(run())
    assert len(calls)==1 and events==[{"type":"preview_end","state":"rejected"}]


@pytest.mark.parametrize("message",[
    "我从南昌出发，预算800元，推荐几个轻松的城市比较，不要保存。",
    "节奏轻松，总预算800元，请把交通住宿餐饮游玩费用拆分并合计。",
])
def test_budget_comparison_and_allocation_take_precedence_without_early_model_stream(monkeypatch,message):
    ctx=context(message)
    comparing="城市比较" in message
    payload=({"options":[{"name":"九江","themes":["old_streets"]},{"name":"景德镇","themes":["culture"]}]}
        if comparing else {"response_text":"待核实费用。"})
    run,calls,events=run_provider(monkeypatch,ctx,payload)
    asyncio.run(run())
    expected="budget_destination_comparison" if comparing else "general_knowledge_reply"
    assert len(calls)==1 and calls[0]["text_format"]["name"]==expected
    assert callable(calls[0]['on_content'])
    assert not any(e.get('type') == 'preview' or '未经校验' in e.get('delta','') for e in events)


def test_normal_chat_retains_its_free_prose_and_streaming(monkeypatch):
    ctx=context("成都有什么小吃？",destination="成都")
    run,calls,_=run_provider(monkeypatch,ctx,{"response_text":"可以聊聊蛋烘糕。"})
    assert asyncio.run(run()).response_text=="可以聊聊蛋烘糕。"
    assert calls[0]["text_format"]["name"]=="general_knowledge_reply" and "on_content" in calls[0]


def test_original_direct_question_container_is_not_mistaken_for_a_split_task():
    text="我想去泉州玩两三天，喜欢老街和小吃，节奏轻松一些。先推荐值得去的地方和大概怎么分配，不用创建或保存旅行。"
    ctx=context(text,read_tool_context={"task_context":{"original_request":text,"task_question":text}})
    scope=recommendation_scope(ctx)
    assert scope and scope["ranged_days"] and scope["days"]==2 and scope["range_end"]==3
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
    for option,day in zip(payload["options"],[1,1,2]):
        option.update(day_index=day,role="primary" if day==2 else option["role"])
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
    assert "第1天 · 基础重点" in result.response_text and "第2天 · 基础重点" in result.response_text
    assert "第3天 · 可选延长" in result.response_text and "不是固定日期或时刻表" in result.response_text
    assert "连续遮雨" not in result.response_text
    assert all(claim not in result.response_text for claim in ["最省力","离得不远","走路不多","都在平地"])


@pytest.mark.parametrize("duration,base,upper",[("两三天",2,3),("2-3天",2,3),("三至五天",3,5),("四五天",4,5),("7到8天",7,8)])
def test_flexible_ranges_allocate_base_days_and_optional_extension(duration,base,upper):
    ctx=context(f"泉州想玩{duration}，轻松一些，推荐具体地点和大概怎么分配。")
    scope=recommendation_scope(ctx)
    assert scope["days"]==base and scope["range_end"]==upper
    payload={"options":[{"name":f"去处{day}","theme":"old_streets" if day%2 else "local_food",
        "role":"primary" if day<=base else "optional","day_index":day,"interest_quotes":[]}
        for day in range(1,upper+1)]}
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)
    assert all(f"第{day}天 · 基础重点" in draft.response_text for day in range(1,base+1))
    assert all(f"第{day}天 · 可选延长" in draft.response_text for day in range(base+1,upper+1))
    assert "不是固定日期或时刻表" in draft.response_text and "已保存旅行" not in draft.response_text
    assert "遮雨" not in draft.response_text
    instructions=selection_instructions(scope)
    assert f"BASE day_index 1 through {base}" in instructions and "role=optional only" in instructions


@pytest.mark.parametrize("duration,count",[("三至五天",2),("2-3天",1),("8到9天",8),("3到2天",3)])
def test_invalid_ranges_or_insufficient_exact_count_preserve_original_answer_path(duration,count):
    assert recommendation_scope(context(f"泉州{duration}轻松玩，推荐{count}个具体地点和大概怎么分配。")) is None


@pytest.mark.parametrize("mutation",["missing_base","optional_base_only","primary_extension","skipped_extension","out_of_range"])
def test_flexible_wire_cannot_omit_base_days_or_commit_optional_extension(mutation):
    ctx=context("泉州2到4天，轻松一点，推荐地点和大概怎么分配。")
    payload={"options":[{"name":f"去处{day}","theme":"old_streets","role":"primary" if day<=2 else "optional",
        "day_index":day,"interest_quotes":[]} for day in range(1,5)]}
    if mutation=="missing_base":payload["options"].pop(1)
    if mutation=="optional_base_only":payload["options"][1]["role"]="optional"
    if mutation=="primary_extension":payload["options"][2]["role"]="primary"
    if mutation=="skipped_extension":payload["options"].pop(2)
    if mutation=="out_of_range":payload["options"][3]["day_index"]=5
    with pytest.raises(ValueError):
        render_recommendations(RecommendationSelection.model_validate(payload),ctx,recommendation_scope(ctx))


def test_two_day_base_can_leave_third_day_unfilled_without_inventing_extra_place():
    ctx=context("泉州两三天，轻松一点，只推荐2个具体地点和大概怎么分配。")
    payload=selection();payload["options"].pop()
    for day,option in enumerate(payload["options"],1):option.update(day_index=day,role="primary",interest_quotes=[])
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,recommendation_scope(ctx))
    assert "第1天 · 基础重点" in draft.response_text and "第2天 · 基础重点" in draft.response_text
    assert "第3天 · 可选延长" in draft.response_text and "先留作休息" in draft.response_text
    assert len(draft.suggestions)==2


def test_theme_role_choices_are_short_distinct_and_repeated_theme_not_repeated_explanation():
    ctx=context();payload=selection()
    payload["options"][1].update(theme="old_streets",role="primary")
    payload["options"][2].update(theme="old_streets",role="optional")
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,recommendation_scope(ctx))
    summaries=[item.summary for item in draft.suggestions]
    assert len(set(summaries))==3 and all(len(text)<45 for text in summaries)
    assert draft.response_text.count("以街巷观察为重点")==1
    assert "用它替换其他主题" in draft.response_text
    from app.companion_answer_reliability import control_draft
    controlled,issues=control_draft(draft,ctx.current_message,ctx.assistant_context)
    assert controlled.response_text==draft.response_text and not issues



def test_trusted_single_advice_leaf_recovers_real_correction_request_before_gating():
    original="我想看具体地点，不要只提醒我少排一点。请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间。"
    quote="请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间"
    ctx=context(quote,read_tool_context={"task_context":{"original_request":original,"task_question":quote,"single_read_task":True}})
    scope=recommendation_scope(ctx)
    assert scope and scope["request"]==original
    payload=selection()
    for option in payload["options"]:option["interest_quotes"]=["留出吃饭休息时间"]
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)
    assert all(name in draft.response_text for name in ["西街","开元寺","中山路"])
    assert "连续遮雨条件" not in draft.response_text


@pytest.mark.parametrize("marker",[None,False,"true",1])
def test_truncated_leaf_without_exact_server_single_advice_marker_stays_out(marker):
    original="轻松玩三天，推荐三处具体地点。"
    quote="推荐三处具体地点"
    task={"original_request":original,"task_question":quote}
    if marker is not None:task["single_read_task"]=marker
    assert recommendation_scope(context(quote,read_tool_context={"task_context":task})) is None


@pytest.mark.parametrize("suffix",["另外解释开元寺的历史。","顺便查询开放时间。","请解释为什么这些地方适合老人。"])
def test_single_advice_marker_cannot_hide_omitted_compound_factual_question(suffix):
    quote="推荐三处具体地点，不爬山，节奏轻松"
    original=quote+"。"+suffix
    ctx=context(quote,read_tool_context={"task_context":{"original_request":original,"task_question":quote,"single_read_task":True}})
    assert recommendation_scope(ctx) is None


def test_full_original_advice_preserves_omitted_quantity_days_and_interest_source():
    original="喜欢老街，轻松一点，泉州三天只选三处具体地点。请推荐怎么分配。"
    quote="请推荐怎么分配"
    ctx=context(quote,read_tool_context={"task_context":{"original_request":original,"task_question":quote,"single_read_task":True}})
    scope=recommendation_scope(ctx)
    assert scope and scope["count"]==3 and scope["days"]==3
    payload=selection()
    for day,option in enumerate(payload["options"],1):option.update(day_index=day,role="primary",interest_quotes=["喜欢老街"])
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)
    assert "呼应你提到的" not in draft.response_text and "第3天" in draft.response_text
    payload["options"][0]["interest_quotes"]=["喜欢登山"]
    filtered=render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)
    assert "喜欢登山" not in filtered.response_text and "呼应你提到的" not in filtered.response_text
    assert len(filtered.suggestions)==3


@pytest.mark.parametrize("task",[
    {"original_request":"推荐三处轻松地点。","task_question":"别的问题","single_read_task":True},
    {"original_request":"推荐三处轻松地点。","task_question":"推荐不存在的子句，节奏轻松","single_read_task":True},
])
def test_server_marker_does_not_accept_mismatched_question_or_nonliteral_fragment(task):
    text="推荐不存在的子句，节奏轻松"
    assert recommendation_scope(context(text,read_tool_context={"task_context":task})) is None


def test_trusted_real_correction_leaf_keeps_one_model_call_and_no_raw_stream(monkeypatch):
    original="我想看具体地点，不要只提醒我少排一点。请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间。"
    quote="请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间"
    ctx=context(quote,read_tool_context={"task_context":{"original_request":original,"task_question":quote,"single_read_task":True}})
    payload=selection()
    for option in payload["options"]:option["interest_quotes"]=[]
    run,calls,events=run_provider(monkeypatch,ctx,payload)
    draft=asyncio.run(run())
    assert len(calls)==1 and calls[0]["text_format"]["name"]=="adapted_place_recommendations"
    assert callable(calls[0]['on_content']) and events==[{"type":"answer_delta","delta":draft.response_text}]



def test_only_redundant_null_envelope_day_is_semantically_equivalent_and_input_is_preserved():
    payload=selection();payload["day_index"]=None
    original=deepcopy(payload)
    parsed=RecommendationSelection.model_validate(payload)
    assert payload==original and "day_index" in payload
    assert parsed.model_dump()==RecommendationSelection.model_validate(selection()).model_dump()
    ctx=context();scope=recommendation_scope(ctx)
    assert render_recommendations(parsed,ctx,scope)==render_recommendations(RecommendationSelection.model_validate(selection()),ctx,scope)


@pytest.mark.parametrize("extra",[
    {"day_index":1},{"day_index":0},{"day_index":False},{"day_index":"null"},{"day_index":[]},
    {"day_index":None,"summary":"都是平地"},{"day_index":None,"authority":"verified"},{"summary":"走路不多"},
])
def test_envelope_compatibility_still_rejects_nonnull_days_and_other_extras(extra):
    with pytest.raises(ValidationError):RecommendationSelection.model_validate({**selection(),**extra})


@pytest.mark.parametrize("mutation",["unknown_option_key","claim_name","quantity","missing_day_group"])
def test_null_envelope_compatibility_does_not_relax_option_or_request_validation(mutation):
    payload=selection();payload["day_index"]=None
    ctx=context();scope=recommendation_scope(ctx)
    if mutation=="unknown_option_key":payload["options"][0]["shelter"]="全程避雨"
    if mutation=="claim_name":payload["options"][0]["name"]="西街都在平地"
    if mutation=="quantity":payload["options"].pop()
    if mutation=="missing_day_group":
        ctx=context("泉州三天，轻松一点，推荐三处具体地点怎么分配。")
        scope=recommendation_scope(ctx)
    with pytest.raises(ValueError):render_recommendations(RecommendationSelection.model_validate(payload),ctx,scope)


def test_null_envelope_compatibility_keeps_one_provider_call_and_one_validated_stream(monkeypatch):
    payload=selection();payload["day_index"]=None
    run,calls,events=run_provider(monkeypatch,context(),payload)
    draft=asyncio.run(run())
    assert len(calls)==1 and callable(calls[0]['on_content'])
    assert events==[{"type":"answer_delta","delta":draft.response_text}]
    assert 'root object has exactly ONE key: "options"' in calls[0]["instructions"]
    assert 'day_index belongs INSIDE EACH option only, never at root' in calls[0]["instructions"]
    schema=calls[0]["text_format"]["schema"]
    assert set(schema["properties"])=={"options"} and schema["additionalProperties"] is False


def test_nonnull_envelope_day_is_rejected_once_without_retry_or_public_text(monkeypatch):
    payload=selection();payload["day_index"]=1
    run,calls,events=run_provider(monkeypatch,context(),payload)
    with pytest.raises(Exception):asyncio.run(run())
    assert len(calls)==1 and events==[{"type":"preview_end","state":"rejected"}]



@pytest.mark.parametrize("unsupported",["喜欢登山","老街和小吃真好", "", "不爬山"*31])
def test_unsupported_optional_interest_echo_is_omitted_as_a_whole_unit(unsupported):
    ctx=context();payload=selection()
    for option in payload["options"]:option["interest_quotes"]=[unsupported]
    parsed=RecommendationSelection.model_validate(payload)
    before=parsed.model_dump()
    draft=render_recommendations(parsed,ctx,recommendation_scope(ctx))
    assert parsed.model_dump()==before
    assert len(draft.suggestions)==3 and all(option["name"] in draft.response_text for option in payload["options"])
    assert "呼应你提到的" not in draft.response_text and "；。" not in draft.response_text
    assert "连续遮雨条件" not in draft.response_text


def test_current_optional_interest_echo_survives_alongside_unsupported_echo():
    ctx=context();payload=selection()
    payload["options"][0]["interest_quotes"]=["老街","喜欢爬山","老街"]
    payload["options"][1]["interest_quotes"]=[]
    payload["options"][2]["interest_quotes"]=[]
    draft=render_recommendations(RecommendationSelection.model_validate(payload),ctx,recommendation_scope(ctx))
    assert "呼应你提到的" not in draft.response_text
    assert "喜欢爬山" not in draft.response_text and "老街、老街" not in draft.response_text


def test_actual_7fa_six_place_payload_with_historical_interests_keeps_one_complete_answer(monkeypatch):
    # Exact selection fields captured in the explicit developer diagnostic:
    # recommendation-diagnostic-7fa905d-setup-corrected.json; not an independent
    # new model assessment and not a current fact/authority fixture.
    original="我想看具体地点，不要只提醒我少排一点。请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间。"
    quote="请给几处能比较的去处，说明怎么取舍；不爬山，留出吃饭休息时间"
    payload={"options":[
        {"name":"西街","theme":"old_streets","role":"primary","day_index":None,
            "interest_quotes":["喜欢老街和小吃","节奏轻松一些","不爬山，留出吃饭休息时间"]},
        {"name":"金鱼巷","theme":"old_streets","role":"primary","day_index":None,"interest_quotes":["喜欢老街和小吃"]},
        {"name":"中山路历史文化街区","theme":"architecture","role":"primary","day_index":None,"interest_quotes":["喜欢老街和小吃"]},
        {"name":"开元寺","theme":"culture","role":"optional","day_index":None,"interest_quotes":["节奏轻松一些"]},
        {"name":"天后宫","theme":"culture","role":"optional","day_index":None,"interest_quotes":["节奏轻松一些"]},
        {"name":"蟳埔村","theme":"village","role":"optional","day_index":None,"interest_quotes":["喜欢老街和小吃"]},
    ]}
    ctx=context(quote,read_tool_context={"task_context":{"original_request":original,"task_question":quote,"single_read_task":True}})
    run,calls,events=run_provider(monkeypatch,ctx,payload)
    draft=asyncio.run(run())
    assert len(draft.suggestions)==6 and all(option["name"] in draft.response_text for option in payload["options"])
    assert "喜欢老街和小吃" not in draft.response_text and "节奏轻松一些" not in draft.response_text
    assert "呼应你提到的" not in draft.response_text
    assert "呼应你提到的“”" not in draft.response_text and "；。" not in draft.response_text
    assert "连续遮雨条件" not in draft.response_text and not draft.evidence_refs
    assert len(calls)==1 and callable(calls[0]['on_content'])
    assert events==[{"type":"answer_delta","delta":draft.response_text}]
    from app.companion_answer_reliability import control_draft
    controlled,issues=control_draft(draft,ctx.current_message,ctx.assistant_context)
    assert controlled.response_text==draft.response_text and not issues


@pytest.mark.parametrize("mutation",["duplicate","no_primary","unrequested_day"])
def test_unsupported_echo_cannot_bypass_other_recommendation_guards(mutation):
    payload=selection()
    for option in payload["options"]:option["interest_quotes"]=["历史里提过的兴趣"]
    if mutation=="duplicate":payload["options"][1]["name"]=payload["options"][0]["name"]
    if mutation=="no_primary":
        for option in payload["options"]:option["role"]="optional"
    if mutation=="unrequested_day":payload["options"][0]["day_index"]=1
    ctx=context()
    with pytest.raises(ValueError):render_recommendations(RecommendationSelection.model_validate(payload),ctx,recommendation_scope(ctx))
