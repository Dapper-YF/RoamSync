"""Budget comparisons cannot reintroduce prices through free model prose."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from app.companion_budget_comparison import (BudgetDestinationSelection, comparison_scope,
    render_comparison, selection_from_draft)
from app.companion_contracts import CompanionContext, CompanionDraft, InformationNeed
from app.companion_answer_reliability import control_draft
from app.travel_goal_router import route_travel_goal


ORIGINAL = "我从南昌出发，这个周末想出去玩两天，总预算800元，必须包含往返交通、住宿和餐饮。你觉得去哪里合适？先帮我比较，不要创建或保存行程。"
FIRST_FAILURE = ("橘子洲、岳麓山都免费，主要花钱在吃，人均不算高。景德镇：车程相近，门票支出很少，价格通常比省会城市友好。"
    "九江：车程最短，住宿加门票可能吃掉预算的一半以上。我的倾向：预算优先选景德镇，两者交通成本接近。")


def context(message=ORIGINAL, **values):
    return CompanionContext(current_message=message, travel_goal=route_travel_goal(message), **values)


def selection():
    return {"options": [{"name":"景德镇", "themes":["architecture", "exhibition"]},
        {"name":"长沙", "themes":["local_food", "old_streets"]},
        {"name":"九江", "themes":["waterfront"]}]}


def test_original_request_renders_complete_unranked_interest_paragraphs_with_budget_scope_once():
    ctx=context()
    draft=render_comparison(BudgetDestinationSelection.model_validate(selection()))
    controlled, issues=control_draft(draft, ORIGINAL, ctx)
    again, second_issues=control_draft(controlled, ORIGINAL, ctx)
    assert controlled==again and issues==second_issues==["output_budget_quotes_unknown"]
    assert controlled.response_text.count("整趟预算800元")==1
    assert "南昌" in controlled.response_text and "周末" in controlled.response_text
    for name in ("景德镇", "长沙", "九江"):
        paragraph=next(p for p in controlled.response_text.split("\n\n") if p.startswith(name+"："))
        assert "往返交通、住宿和餐饮报价" in paragraph and "可用游玩时间均未知" in paragraph
    assert "排列顺序不代表预算排名" in controlled.response_text
    assert "不能据此判断哪座城市能在这笔预算内成行" in controlled.response_text
    assert len(controlled.suggestions)==3 and all(s.suggestion_type=="destination" for s in controlled.suggestions)
    assert not controlled.evidence_refs and not controlled.visual_subjects and not controlled.outline_days


def test_real_failed_prose_is_discarded_as_a_unit_instead_of_partial_word_deletion():
    result,issues=control_draft(CompanionDraft(response_text=FIRST_FAILURE),ORIGINAL,context())
    assert "800元" in result.response_text and "output_budget_quotes_unknown" in issues
    assert not result.suggestions
    assert not any(word in result.response_text for word in ["免费","人均不算高","车程相近","门票支出很少", "省会城市友好","车程最短","一半以上","优先选景德镇","交通成本接近"])


def test_free_prose_cannot_contaminate_valid_selection_or_other_public_fields():
    draft=render_comparison(BudgetDestinationSelection.model_validate(selection())).model_copy(update={
        "response_text":FIRST_FAILURE, "analysis_summary":"预算优先选景德镇，费用更低。"})
    controlled,_=control_draft(draft,ORIGINAL,context())
    assert controlled.analysis_summary=="" and "费用更低" not in controlled.response_text
    assert "景德镇：" in controlled.response_text and "免费" not in controlled.response_text
    assert selection_from_draft(controlled).model_dump()==selection()


@pytest.mark.parametrize("field,value",[("price",100),("travel_minutes",20),("priority",1),
    ("feasible",True),("reason","比其他城市便宜"),("summary","人均不高")])
def test_selection_wire_has_no_cost_feasibility_or_ranking_channel(field,value):
    payload=selection();payload["options"][0][field]=value
    with pytest.raises(ValidationError):BudgetDestinationSelection.model_validate(payload)


@pytest.mark.parametrize("mutation",["one", "five", "duplicate", "claim_name", "numeric_name", "unknown_theme", "duplicate_theme"])
def test_invalid_identity_quantity_and_themes_fail_closed(mutation):
    payload=selection()
    if mutation=="one":payload["options"]=payload["options"][:1]
    if mutation=="five":payload["options"]+=payload["options"][:2]
    if mutation=="duplicate":payload["options"][1]["name"]="景德镇"
    if mutation=="claim_name":payload["options"][0]["name"]="更适合预算的景德镇"
    if mutation=="numeric_name":payload["options"][0]["name"]="景德镇100元"
    if mutation=="unknown_theme":payload["options"][0]["themes"]=["cheap_food"]
    if mutation=="duplicate_theme":payload["options"][0]["themes"]=["culture","culture"]
    with pytest.raises(ValidationError):BudgetDestinationSelection.model_validate(payload)


@pytest.mark.parametrize("name",["泉州免费游", "南昌零元畅玩"])
def test_destination_name_cannot_advertise_a_free_trip(name):
    payload=selection();payload["options"][0]["name"]=name
    with pytest.raises(ValidationError,match="budget_destination_name_contains_claim"):
        BudgetDestinationSelection.model_validate(payload)


@pytest.mark.parametrize("message",["总预算800元，请把交通住宿餐饮游玩拆成四项并合计。", "南昌有什么历史？", "我总共花了800元，去哪比较合适？",
    "每天预算800元，去哪里合适？", "总预算800元，去哪里合适？另外解释瓷器烧制历史。"])
def test_other_tasks_do_not_enter_narrow_comparison(message):
    assert comparison_scope(context(message)) is None


def test_stored_cap_is_server_slot_not_inferred_from_trip_or_old_assistant_prose():
    message="从合肥出发，周末去哪里比较合适？"
    memory={"conversation_memory":{"slots":{"budget":{"value":"901.03元","source_quote":"整趟预算901.03元"}}}}
    ctx=context(message,assistant_context=memory)
    assert comparison_scope(ctx)["budget"]["total_fen"]==90103
    output,_=control_draft(render_comparison(BudgetDestinationSelection.model_validate(selection())),message,ctx)
    assert "901.03元" in output.response_text and "合肥" in output.response_text
    assert comparison_scope(context(message)) is None
    memory["conversation_memory"]["slots"]["budget"]["value"]="900元"
    assert comparison_scope(ctx) is None


def provider_setup(monkeypatch,payload):
    import app.companion_provider as module
    from app.assistant_stream import stream_sink
    calls=[];events=[]
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,"get_settings",lambda:SimpleNamespace(planner_api_key=SecretStr("test"),planner_model="test",planner_provider="glm"))
    monkeypatch.setattr(module,"build_model_client",lambda settings:Client())
    async def respond(*args,**kwargs):
        calls.append(kwargs)
        encoded=json.dumps(payload,ensure_ascii=False)
        # The current stream contract has a decoder for all response shapes.
        # Budget comparisons must still withhold prose until full validation.
        if kwargs.get('on_content'):
            for offset in range(0,len(encoded),13):
                kwargs['on_content'](encoded[offset:offset+13])
                assert not any(event['type']=='answer_delta' for event in events)
        return SimpleNamespace(status="completed",output_text=encoded,usage=None,finish_reason="stop")
    monkeypatch.setattr(module,"create_model_response",respond)
    async def run():
        token=stream_sink.set(events.append)
        try:return await module.ModelCompanionProvider().generate(context(),InformationNeed(general_knowledge_allowed=True))
        finally:stream_sink.reset(token)
    return run,calls,events


def test_one_existing_model_call_streams_only_final_scoped_server_text(monkeypatch):
    run,calls,events=provider_setup(monkeypatch,selection())
    draft=asyncio.run(run())
    assert len(calls)==1 and calls[0]["text_format"]["name"]=="budget_destination_comparison"
    assert callable(calls[0]['on_content'])
    final,_=control_draft(draft,ORIGINAL,context())
    assert draft.response_text==final.response_text
    assert events==[{"type":"answer_delta","delta":final.response_text}]


def test_invalid_comparison_does_not_retry_or_emit_model_prose(monkeypatch):
    payload=selection();payload["options"][0]["summary"]="车程短，省钱。"
    run,calls,events=provider_setup(monkeypatch,payload)
    with pytest.raises(Exception):asyncio.run(run())
    assert len(calls)==1 and events==[{'type':'preview_end','state':'rejected'}]


def test_public_runtime_keeps_unknown_quote_gap_and_stream_matches_final_body(monkeypatch):
    import app.companion_provider as module
    from app.assistant_stream import stream_sink
    from app.companion_runtime import CompanionRuntime
    _,calls,events=provider_setup(monkeypatch,selection())
    class Reader:
        async def load(self,context,need):return context
    async def run():
        token=stream_sink.set(events.append)
        try:
            return await CompanionRuntime(Reader(),module.ModelCompanionProvider(),
                approved_need=InformationNeed(general_knowledge_allowed=True)).run(
                    session_id="budget-developer-regression",turn_id="first",message=ORIGINAL,
                    goal=route_travel_goal(ORIGINAL),messages=[],
                    read_tool_context={"task_context":{"original_request":ORIGINAL,"task_question":ORIGINAL}})
        finally:stream_sink.reset(token)
    result=asyncio.run(run())
    assert len(calls)==1 and result.status=="needs_information"
    assert any(gap.code=="live_fact_unavailable" for gap in result.information_gaps)
    assert events==[{"type":"answer_delta","delta":result.response_text}]
    assert result.response_text.count("整趟预算800元")==1



def test_scoped_budget_destination_binding_validates_selection_and_ignores_shared_city():
    from app.companion_budget_comparison import destination_bindings
    draft=render_comparison(BudgetDestinationSelection.model_validate(selection()))
    ctx=context(current_destination="玩两天")
    assert destination_bindings(draft,ctx)=={"景德镇":"景德镇","长沙":"长沙","九江":"九江"}
    assert destination_bindings(draft,context("成都有什么小吃？",current_destination="成都"))=={}
    assert destination_bindings(CompanionDraft(response_text="比较城市",suggestions=[draft.suggestions[0]]),ctx)=={}
    malformed=draft.model_copy(update={"suggestions":[s.model_copy(update={"summary":"任意模型理由"}) for s in draft.suggestions]})
    assert destination_bindings(malformed,ctx)=={}


@pytest.mark.parametrize("stale_city",["玩","玩两天","南京"])
def test_budget_runtime_binds_each_city_and_selected_followup_uses_its_saved_identity(monkeypatch,stale_city):
    from app.companion_runtime import CompanionRuntime
    from app.companion_state import project_conversation,resolve_suggestions
    import app.companion_provider as module
    _,calls,_=provider_setup(monkeypatch,selection())
    class Reader:
        async def load(self,context,need):return context
    async def run():
        runtime=CompanionRuntime(Reader(),module.ModelCompanionProvider(),
            approved_need=InformationNeed(general_knowledge_allowed=True))
        envelope={"browsing_city":stale_city,"conversation_memory":{"version":1,"slots":{"city":{"value":stale_city}},"preferences":[],"requirements":[]}}
        first=await runtime.run(session_id="budget-city-bindings",turn_id="first",message=ORIGINAL,
            goal=route_travel_goal(ORIGINAL),messages=[],assistant_context=envelope,
            read_tool_context={"task_context":{"original_request":ORIGINAL,"task_question":ORIGINAL}})
        assert first.conversation_destination is None
        assert {s.title:s.destination for s in first.suggestions}=={"景德镇":"景德镇","长沙":"长沙","九江":"九江"}
        assert all(s.grounding=="unverified_proposal" for s in first.suggestions)
        history=[{"id":"first","user":ORIGINAL,"companion_result":first.model_dump(mode="json")}]
        picked,gaps=resolve_suggestions("第二个聊聊",project_conversation(history))
        assert not gaps and picked[0].destination=="长沙"
        seen=[]
        class Followup:
            async def generate(self,ctx,need):
                seen.append(ctx.current_destination)
                return CompanionDraft(response_text="可以继续讨论这个候选；尚未保存旅行。")
        for followup in ["第二个聊聊","聊聊长沙",first.suggestions[1].suggestion_id+" 聊聊"]:
            second=await CompanionRuntime(Reader(),Followup(),approved_need=InformationNeed(general_knowledge_allowed=True)).run(
                session_id="budget-city-bindings",turn_id="second",message=followup,goal=route_travel_goal(followup),
                messages=history,assistant_context=envelope)
            assert second.conversation_destination=="长沙"
            assert second.resolved_suggestion_refs==[first.suggestions[1].suggestion_id]
        assert seen==["长沙"]*3
        return first
    result=asyncio.run(run())
    assert len(calls)==1 and len(result.suggestions)==3


def test_ordinary_place_and_generic_destination_suggestions_keep_existing_city_binding():
    from app.companion_runtime import CompanionRuntime
    from app.companion_contracts import SuggestionDraft
    class Reader:
        async def load(self,context,need):return context
    class Provider:
        async def generate(self,ctx,need):
            return CompanionDraft(response_text="可以先比较兴趣。",suggestions=[
                SuggestionDraft(title="春熙路",summary="街区观察"),
                SuggestionDraft(suggestion_type="destination",title="任意提议",summary="自由模型说明")])
    async def run():
        message="成都有什么去处？"
        return await CompanionRuntime(Reader(),Provider(),approved_need=InformationNeed(general_knowledge_allowed=True)).run(
            session_id="normal-city-binding",turn_id="first",message=message,goal=route_travel_goal(message),
            messages=[],assistant_context={"browsing_city":"成都"})
    result=asyncio.run(run())
    assert all(s.destination=="成都" for s in result.suggestions)
