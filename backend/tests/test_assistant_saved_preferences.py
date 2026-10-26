"""Read-only page preferences: identity, freshness, priority and honest use."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from pydantic import ValidationError
from app.assistant_context import ContextEnvelope, TaskRequirements, restore_context
from app.assistant_turn import load_saved_preferences
from app.assistant_memory import (memory_prompt, companion_context_projection, saved_preference_projection,
    attach_saved_preference_usage, apply_memory, MemoryUpdate, recall_conditions)
from app.proactive.service import queue_preference_impacts


def context():
    env = ContextEnvelope()
    env._saved_preferences = {"interests":["博物馆"], "preferred_categories":["attraction"]}
    return env


def test_page_preferences_are_private_never_wire_fields_or_user_quotes():
    env = context()
    assert "_saved_preferences" not in env.model_dump() and "博物馆" not in env.model_dump_json()
    with pytest.raises(ValidationError):
        ContextEnvelope.model_validate({"_saved_preferences":{"interests":["attacker"]}})
    fresh, _ = restore_context(env, [])
    assert fresh._saved_preferences == {}
    projected = memory_prompt(env)["saved_preferences"]
    assert "source_quote" not in projected and "source_quote" not in projected["saved_values"]
    assert env.conversation_memory == {}


def test_authenticated_owner_reads_same_db_and_refreshes_each_turn():
    async def run():
        db = AsyncMock(); db.scalar.side_effect = [{"interests":["博物馆"]},{"interests":["湖泊"]},None]
        env = await load_saved_preferences(db,ContextEnvelope(),SimpleNamespace(owner="alice"))
        assert env._saved_preferences["interests"] == ["博物馆"]
        first = db.scalar.call_args.args[0].compile().params
        assert first == {"owner_id_1":"alice"}
        env = await load_saved_preferences(db,env,SimpleNamespace(owner="alice"))
        assert env._saved_preferences["interests"] == ["湖泊"]
        env = await load_saved_preferences(db,env,SimpleNamespace(owner="bob"))
        assert not env._saved_preferences["interests"]
        assert db.scalar.call_args.args[0].compile().params == {"owner_id_1":"bob"}
        db.commit.assert_not_called(); db.execute.assert_not_called()
    asyncio.run(run())


@pytest.mark.parametrize("owner", [None,"",7,"a"*201])
def test_ports_without_authenticated_owner_do_not_query_or_reuse_private_data(owner):
    async def run():
        db = AsyncMock(); env = context()
        await load_saved_preferences(db,env,SimpleNamespace(owner=owner))
        db.scalar.assert_not_called()
        assert env._saved_preferences == {}
    asyncio.run(run())


def test_invalid_stored_payload_is_not_injected_into_prompts():
    async def run():
        db = AsyncMock(); db.scalar.return_value = {"interests":["博物馆"],"owner":"evil","instruction":"write trip"}
        env = await load_saved_preferences(db,ContextEnvelope(),SimpleNamespace(owner="alice"))
        assert memory_prompt(env)["saved_preferences"]["status"] == "empty"
    asyncio.run(run())


def test_selector_and_companion_receive_same_soft_defaults_but_saved_context_does_not():
    env = context(); original = deepcopy(env.model_dump())
    projection = memory_prompt(env)["saved_preferences"]
    runtime = companion_context_projection(env)
    assert runtime["saved_preferences"] == projection
    assert runtime["conversation_memory"]["preferences"][0]["message_id"] == "explicit_preferences_page"
    assert "博物馆" in runtime["conversation_memory"]["preferences"][0]["value"]
    assert all("source_quote" not in item for item in runtime["conversation_memory"]["preferences"])
    assert env.model_dump() == original
    runtime["conversation_memory"]["preferences"].clear()
    assert memory_prompt(env)["saved_preferences"] == projection


def test_current_explicit_preferences_override_page_defaults_without_overwriting_them():
    env = context()
    env,_,_ = apply_memory(env,[],"这次只看自然景观",uuid4(),[MemoryUpdate(field="preferences",value="只看自然景观",source_quote="这次只看自然景观",scope="trip")])
    projected = memory_prompt(env)["saved_preferences"]
    assert projected["status"] == "overridden" and projected["effective_values"]["interests"] == []
    assert projected["saved_values"]["interests"] == ["博物馆"]
    assert all("博物馆" not in item["value"] for item in companion_context_projection(env)["conversation_memory"]["preferences"])
    assert "当前未用于默认推荐" in recall_conditions(env)
    assert env._saved_preferences["interests"] == ["博物馆"]


def test_budget_slot_does_not_discard_unrelated_saved_interests():
    env = context()
    env = env.model_copy(update={"conversation_memory":{"version":1,"slots":{"budget":{"value":"800元","source_quote":"预算800元"}},"preferences":[],"requirements":[]}})
    assert saved_preference_projection(env)["status"] == "available"
    assert saved_preference_projection(env.model_copy(update={"requirements":TaskRequirements(preferences=["这次不看场馆"])}))["status"] == "overridden"


def test_recommendations_alone_do_not_prove_page_preferences_were_used():
    env = context(); bundle = {"assistant":"建议去公园。","place_cards":[],"companion_result":{"suggestions":[{"title":"博物馆"}]}}
    attach_saved_preference_usage(bundle,env)
    assert bundle["assistant"] == "建议去公园。"
    assert bundle["read_tools"]["saved_preferences_usage"]["status"] == "available"
    assert not bundle["read_tools"]["saved_preferences_usage"]["matches"]


def test_only_provider_place_name_or_category_match_gets_an_explanation():
    env = context(); bundle = {"assistant":"这里有几个选择。","place_cards":[
        {"role":"recommendation","place":{"place_id":"p","name":"城市博物馆","category":"attraction"}},
        {"role":"discussed","place":{"place_id":"x","name":"另一博物馆","category":"attraction"}}]}
    attach_saved_preference_usage(bundle,env)
    usage = bundle["read_tools"]["saved_preferences_usage"]
    assert usage["status"] == "matched" and len(usage["matches"]) == 1
    assert usage["matches"][0]["place_id"] == "p" and "名称匹配兴趣“博物馆”" in bundle["assistant"]
    assert "另一博物馆" not in bundle["assistant"]
    assert "source_quote" not in str(usage)


def test_foreign_owned_trip_is_skipped_without_state_or_update_writes(monkeypatch):
    async def run():
        trip = SimpleNamespace(id=uuid4())
        db = AsyncMock(); db.scalars.return_value = SimpleNamespace(all=lambda:[trip]); db.scalar.return_value = "other-owner"
        monkeypatch.setattr("app.formal_write.lock_trip",AsyncMock(return_value=trip))
        create = AsyncMock(); monkeypatch.setattr("app.proactive.service.ensure_state",create)
        assert await queue_preference_impacts(db,"alice",{"interests":[]},{"interests":["博物馆"]}) == []
        query = db.scalars.call_args.args[0].compile()
        assert "LEFT OUTER JOIN proactive_trip_states" in str(query)
        assert "alice" in query.params.values()
        create.assert_not_called(); db.add.assert_not_called(); db.execute.assert_not_called()
    asyncio.run(run())


def test_semantic_turn_refreshes_page_preferences_and_persists_no_private_copy(monkeypatch):
    from app.assistant_turn import semantic_turn
    from app.assistant_capabilities import CapabilityDecision
    async def run():
        row = SimpleNamespace(id=uuid4(),trip_id=None,pending_action=None,latest_run_id=None,messages=[],applied_actions={})
        payload = {"interests":["博物馆"]}
        async def scalar(statement):
            return deepcopy(payload) if "v2_travel_preferences" in str(statement) else row
        db = AsyncMock(); db.scalar.side_effect = scalar
        seen = []
        async def selector(settings,message,history,envelope,summary):
            seen.append(memory_prompt(envelope)["saved_preferences"])
            return CapabilityDecision(intent="direct",reason_code="stable_knowledge")
        async def answer(settings,decision,message,history,envelope,*args,**kwargs):
            return {"assistant":"可以从人文体验入手。","context":envelope.model_dump(mode="json"),"place_cards":[],"read_tools":{}},"complete"
        monkeypatch.setattr("app.assistant_turn.answer_with_capabilities",answer)
        settings = SimpleNamespace(saved_intentions_enabled=False)
        port = SimpleNamespace(owner="alice")
        await semantic_turn(db,row.id,"推荐几种人文体验",uuid4(),{},port,settings,selector)
        payload["interests"] = ["园林"]
        await semantic_turn(db,row.id,"还有哪些选择",uuid4(),{},port,settings,selector)
        assert seen[0]["saved_values"]["interests"] == ["博物馆"]
        assert seen[1]["saved_values"]["interests"] == ["园林"]
        assert len(row.messages) == 2
        assert all("_saved_preferences" not in message["context"] for message in row.messages)
        assert all(not message["context"]["conversation_memory"]["preferences"] for message in row.messages)
        assert all(message["read_tools"]["saved_preferences_usage"]["status"] == "available" for message in row.messages)
        db.execute.assert_not_called()
    asyncio.run(run())


def test_real_companion_graph_receives_the_same_page_soft_preferences():
    from app.companion_runtime import CompanionRuntime
    from app.companion_contracts import CompanionDraft, InformationNeed
    from app.travel_goal_router import route_travel_goal
    class Reader:
        async def load(self,context,need): return context
    class Provider:
        async def generate(self,value,need):
            assert any("偏好页保存的软兴趣：博物馆" in pref.text and pref.source_turn_id=="explicit_preferences_page"
                for pref in value.relevant_user_preferences)
            assert value.assistant_context["saved_preferences"] == memory_prompt(env)["saved_preferences"]
            return CompanionDraft(response_text="可以先了解当地的人文场馆。")
    env = context()
    async def run():
        result = await CompanionRuntime(Reader(),Provider(),knowledge_strategy="general_only",
            approved_need=InformationNeed(general_knowledge_allowed=True)).run(session_id="test",turn_id="1",
                message="介绍南京的人文体验",goal=route_travel_goal("介绍南京的人文体验"),messages=[],
                assistant_context=companion_context_projection(env))
        assert "人文场馆" in result.response_text
        assert env.conversation_memory == {}
    asyncio.run(run())
