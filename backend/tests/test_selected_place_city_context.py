"""Verified selected places supply discussion context, never writer authority."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.assistant_capabilities import CapabilityDecision
from app.assistant_context import ContextEnvelope
from app.assistant_places import PlaceView
from app.assistant_turn import semantic_turn


def place(city="景德镇市",category="local-specialty"):
    return PlaceView(place_id=uuid4(),name="已选门店"+str(uuid4())[:4],city=city,category=category,
        source="amap",retrieved_at="2026-10-27T12:00:00Z")


class Port:
    owner=None
    def __init__(self,places):self.places={p.place_id:p for p in places};self.calls=[]
    async def get_place(self,identity):
        self.calls.append(identity)
        return self.places.get(identity)
    async def search(self,**kwargs):raise AssertionError("selection context must not search or expand the chosen set")


def setup(monkeypatch,places,*,selected=None,city=None,previous=None,return_unrelated=False,selector_city=""):
    row=SimpleNamespace(id=uuid4(),trip_id=None,pending_action=None,latest_run_id=None,messages=[],applied_actions={})
    if previous:
        row.messages=[{"id":str(uuid4()),"user":"先前明确条件","assistant":"原条件", "context":previous.model_dump(mode="json")}]
    db=AsyncMock();db.scalar.return_value=row
    port=Port(places)
    if return_unrelated:
        async def unrelated(identity):port.calls.append(identity);return place()
        port.get_place=unrelated
    seen=[];answers=[]
    async def selector(settings,message,history,envelope,summary):
        seen.append({"city":envelope.browsing_city,"memory":deepcopy(envelope.conversation_memory),
            "selected":list(envelope.discussing_place_ids),"history":deepcopy(history),"message":message,
            "verified_selected_city":envelope._verified_selected_city})
        return CapabilityDecision(intent="direct",reason_code="stable_knowledge",city=selector_city)
    async def answer(settings,decision,message,history,envelope,*args,**kwargs):
        answers.append(decision)
        if decision.intent=="clarify":
            assert envelope._verified_selected_city is None
        return {"assistant":decision.clarification if decision.intent=="clarify" else f"继续讨论{envelope.browsing_city}的已选地点。",
            "context":envelope.model_dump(mode="json"),"place_cards":[],"read_tools":{}},"partial" if decision.intent=="clarify" else "complete"
    monkeypatch.setattr("app.assistant_turn.answer_with_capabilities",answer)
    incoming={"topic_id":"selected-city","discussing_place_ids":[str(v) for v in (selected if selected is not None else [p.place_id for p in places])]}
    if city is not None:incoming['browsing_city']=city
    async def turn(message,context=None):
        result,_,_=await semantic_turn(db,row.id,message,uuid4(),context or incoming,port,
            SimpleNamespace(saved_intentions_enabled=False),selector)
        return result.messages[-1]
    return turn,row,port,seen,answers,incoming


def test_selected_same_city_is_verified_before_selector_and_survives_date_reply_without_memory_promotion(monkeypatch):
    selected=[place(),place(category="shop")]
    turn,row,port,seen,answers,incoming=setup(monkeypatch,selected,city="错误的前端城市")
    async def run():
        first=await turn("请仅以我选中的2个收藏地点作为候选，先确认日期和交通，不要直接保存。")
        assert seen[0]["city"]=="景德镇市"
        assert {p['place']['place_id'] for m in seen[0]['history'] for p in m.get('place_cards',[])}=={str(p.place_id) for p in selected}
        assert "city" not in seen[0]['memory']['slots']
        assert seen[0]['verified_selected_city']==("景德镇市",tuple(sorted((p.place_id for p in selected),key=str)))
        assert first['context']['browsing_city']=="景德镇市"
        # Like free-chat followups, omit client browsing_city. Stored server
        # page context and the same exact selected IDs continue the discussion.
        follow={key:value for key,value in incoming.items() if key!='browsing_city'}
        second=await turn("明天开始，一天，步行。",follow)
        assert seen[1]["city"]=="景德镇市" and "哪座城市" not in second['assistant']
        assert second['context']['browsing_city']=="景德镇市"
        assert seen[1]['verified_selected_city']==seen[0]['verified_selected_city']
        assert '_verified_selected_city' not in second['context']
        assert "city" not in second['context']['conversation_memory']['slots']
        assert second['context']['conversation_memory']['slots']['start_date']['value']
        assert len(port.calls)==4 and set(port.calls)=={p.place_id for p in selected}
        assert all(d.intent=="direct" and not d.candidate_command and not d.planning_draft for d in answers)
        assert row.trip_id is None and row.latest_run_id is None and row.pending_action is None
    asyncio.run(run())


@pytest.mark.parametrize("count",[5,8])
def test_all_selected_ids_and_other_provider_categories_are_retained_without_search(monkeypatch,count):
    selected=[place(category="provider-other") for _ in range(count)]
    turn,_,port,seen,_,_=setup(monkeypatch,selected)
    asyncio.run(turn("只讨论所选收藏，先确认日期和交通。"))
    assert seen[0]['city']=="景德镇市" and len(port.calls)==count
    assert len([p for m in seen[0]['history'] for p in m.get('place_cards',[])])==count


@pytest.mark.parametrize("failure",["missing","mixed_city","wrong_identity","blank_city","unknown_city"])
def test_missing_cross_city_and_invalid_identity_request_clarification_instead_of_guessing(monkeypatch,failure):
    selected=[place(),place()];ids=[p.place_id for p in selected]
    if failure=="missing":ids.append(uuid4())
    if failure=="mixed_city":selected[1]=selected[1].model_copy(update={"city":"南京市"})
    if failure=="blank_city":selected[1]=selected[1].model_copy(update={"city":" "})
    if failure=="unknown_city":selected=[p.model_copy(update={"city":"未知城市"}) for p in selected]
    turn,row,port,seen,answers,_=setup(monkeypatch,selected,selected=ids,city="前端不能作证",return_unrelated=failure=="wrong_identity")
    result=asyncio.run(turn("讨论选中收藏。"))
    assert not seen and answers[0].intent=="clarify"
    assert result['execution_summary']['answer_status']=='partial'
    assert 'city' not in result['context']['conversation_memory']['slots']
    assert row.trip_id is None and row.latest_run_id is None


def memory(city=None,withdrawn=False):
    return ContextEnvelope(topic_id="selected-city",conversation_memory={"version":1,"slots":
        {"city":{"value":city,"source_quote":city,"message_id":"previous"}} if city else {},
        "preferences":[],"requirements":[],"withdrawn":{"city":{"state":"unknown","source_quote":"目的地待定"}} if withdrawn else {}})


def test_withdrawn_city_is_not_restored_from_selected_place_context(monkeypatch):
    selected=[place(),place()]
    turn,_,_,seen,answers,_=setup(monkeypatch,selected,previous=memory(withdrawn=True))
    result=asyncio.run(turn("明天一天步行。"))
    assert not seen and answers[0].intent=="clarify"
    assert "目的地已撤销" in result['assistant']
    assert 'city' not in result['context']['conversation_memory']['slots']


def test_explicit_current_city_correction_clears_old_selection_before_resolution(monkeypatch):
    selected=[place(),place()]
    previous=memory("景德镇");previous=previous.model_copy(update={"browsing_city":"景德镇市","discussing_place_ids":[p.place_id for p in selected]})
    turn,_,port,seen,answers,_=setup(monkeypatch,selected,previous=previous)
    result=asyncio.run(turn("改去南京，一天步行。"))
    assert not port.calls and seen[0]['city']=="南京" and not seen[0]['selected']
    assert seen[0]['verified_selected_city'] is None
    assert result['context']['conversation_memory']['slots']['city']['value']=="南京"
    assert result['goal_routing']['mutation_requested'] is False


def test_active_explicit_city_conflicting_with_selected_set_requires_clarification(monkeypatch):
    selected=[place(),place()]
    turn,_,_,seen,answers,_=setup(monkeypatch,selected,previous=memory("南京"))
    result=asyncio.run(turn("先讨论这些收藏。"))
    assert not seen and answers[0].intent=="clarify"
    assert result['context']['conversation_memory']['slots']['city']['value']=="南京"


def test_empty_selection_never_opens_the_full_catalog(monkeypatch):
    turn,_,port,seen,_,_=setup(monkeypatch,[],selected=[])
    asyncio.run(turn("你好。"))
    assert not port.calls and seen[0]['city'] is None


def test_fixed_ui_city_suffix_keeps_real_server_scalar_city_and_first_turn_on_date_followup(monkeypatch):
    selected=[place(),place()]
    turn,row,port,seen,_,incoming=setup(monkeypatch,selected,city="景德镇市",selector_city="景德镇")
    async def run():
        first=await turn("请讨论景德镇的两个已选收藏地点，先确认日期和交通，不要直接保存。")
        assert first['context']['browsing_city']=="景德镇"
        assert first['context']['conversation_memory']['slots']['city']['value']=="景德镇"
        # Send the SAME frontend context, not the server-returned envelope.
        second=await turn("明天开始，一天，步行。",incoming)
        assert seen[1]['memory']['slots']['city']['value']=="景德镇"
        assert any(m.get('id')==first['id'] for m in seen[1]['history'])
        assert second['context']['conversation_memory']['slots']['city']['value']=="景德镇"
        assert second['context']['conversation_memory']['slots']['start_date']['value']
        assert row.trip_id is None and row.latest_run_id is None
    asyncio.run(run())
