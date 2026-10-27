"""Preserve one real leaf result without inventing a compound result scope."""
import asyncio
from copy import deepcopy

import pytest

import app.assistant_capabilities as module
from app.assistant_capabilities import CapabilityDecision, ReadTask
from app.assistant_context import ContextEnvelope
from app.assistant_stream import stream_sink
from app.travel_goal_router import route_travel_goal


def execute(monkeypatch,leaves,*,clarification="",capabilities=None):
    originals=deepcopy(leaves);calls=[];events=[]
    tasks=[ReadTask(source_quote=f"建议任务{number}",capabilities=capabilities or []) for number in range(len(leaves))]
    decision=CapabilityDecision(intent="lookup",reason_code="stable_knowledge",read_tasks=tasks,
        clarification=clarification)
    async def leaf(settings,decision,message,*args,**kwargs):
        index=int(message.removeprefix("建议任务"));calls.append(index)
        return leaves[index],"complete"
    monkeypatch.setattr(module,"_answer_leaf",leaf)
    async def run():
        sink=stream_sink.set(events.append)
        try:
            return await module.answer_with_capabilities(None,decision,"；".join(task.source_quote for task in tasks),
                [],ContextEnvelope(),None,None,None,"session","turn",route_travel_goal("旅行建议"))
        finally:stream_sink.reset(sink)
    bundle,status=asyncio.run(run())
    assert leaves==originals  # preserving presentation never mutates a leaf
    return bundle,status,calls,events


def structured_leaf():
    return {"assistant":"先比较西街与开元寺的体验。","place_cards":[],"read_tools":{},
        "companion_result":{"response_text":"先比较西街与开元寺的体验。","analysis_summary":"先比较兴趣主题。",
            "status":"completed","grounding_status":"unverified_proposal","information_gaps":[],
            "suggestions":[{"suggestion_id":"suggestion_"+"a"*32,"title":"西街",
                "followup_question":"聊聊西街的街区体验。","grounding":"unverified_proposal",
                "entity_refs":[{"kind":"raw_mention","value":"西街"}]}],
            "answer_evidence_refs":[],"runtime_trace":["generate_interaction"]}}


def test_single_real_leaf_preserves_public_summary_and_original_suggestion_identity(monkeypatch):
    original=structured_leaf()
    bundle,status,calls,events=execute(monkeypatch,[original])
    assert status=="complete" and calls==[0]
    assert bundle["assistant"]==original["assistant"]
    assert bundle["companion_result"]==original["companion_result"]
    assert bundle["read_tools"]["tasks"][0]["status"]=="complete"
    assert events==[{"type":"reset"},{"type":"answer_delta","delta":bundle["assistant"]}]
    bundle["companion_result"]["suggestions"][0]["title"]="changed"
    assert original["companion_result"]["suggestions"][0]["title"]=="西街"


def test_single_leaf_server_clarification_remains_in_stream_and_final_body(monkeypatch):
    original=structured_leaf()
    bundle,status,_,events=execute(monkeypatch,[original],clarification="请确认你想先了解哪一种体验。")
    assert status=="partial"
    assert "请确认你想先了解哪一种体验" in bundle["assistant"]
    # An independently pending clarification is outside advice-only provenance;
    # preserve its visible aggregate text, without promoting a leaf's metadata.
    assert "companion_result" not in bundle
    assert events[-1]["delta"]==bundle["assistant"]


def test_multiple_independent_leaves_do_not_merge_suggestion_ids_or_result_scope(monkeypatch):
    left=structured_leaf();right=structured_leaf()
    right["assistant"]="另一个独立查询结果。"
    right["companion_result"]["response_text"]=right["assistant"]
    right["companion_result"]["suggestions"][0]["title"]="外地街区"
    bundle,status,calls,events=execute(monkeypatch,[left,right])
    assert status=="complete" and sorted(calls)==[0,1]
    assert "companion_result" not in bundle  # even colliding IDs are not blindly combined
    assert left["assistant"] in bundle["assistant"] and right["assistant"] in bundle["assistant"]
    assert len(bundle["read_tools"]["tasks"])==2 and events[-1]["delta"]==bundle["assistant"]


@pytest.mark.parametrize("empty",[None,{},False])
def test_plain_text_single_leaf_does_not_reconstruct_suggestion_identity(monkeypatch,empty):
    leaf={"assistant":"西街、开元寺是两个讨论方向。","place_cards":[],"read_tools":{},"companion_result":empty}
    bundle,status,calls,_=execute(monkeypatch,[leaf])
    assert status=="complete" and calls==[0]
    assert "companion_result" not in bundle and "西街" in bundle["assistant"]


def test_single_leaf_with_namespaced_web_sources_does_not_copy_old_reference_metadata(monkeypatch):
    leaf=structured_leaf()
    leaf["assistant"]+=" [1]"
    leaf["read_tools"]={"web_search":{"sources":[{"source_id":"source_1","title":"source","url":"https://example.org/source"}]}}
    leaf["companion_result"]["answer_evidence_refs"]=["source_1"]
    bundle,_,_,_=execute(monkeypatch,[leaf])
    assert "companion_result" not in bundle
    assert bundle["read_tools"]["web_search"]["sources"][0]["source_id"]=="task_1_source_1"
    assert "[1]" in bundle["assistant"]


@pytest.mark.parametrize("capabilities",[["facts"],["itinerary"],["poi"],["poi","route"]])
def test_non_advice_single_read_keeps_existing_projection_without_copying_fact_scope(monkeypatch,capabilities):
    bundle,status,calls,_=execute(monkeypatch,[structured_leaf()],capabilities=capabilities)
    assert calls==[0] and "companion_result" not in bundle
    assert bundle["read_tools"]["tasks"][0]["capabilities"]==capabilities
