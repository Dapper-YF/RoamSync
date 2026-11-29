"""User-facing preview boundaries, independently selected adjacent counterexamples.

These deterministic checks do not stand in for live model/AMap/SQL acceptance.
"""
from datetime import date

import pytest

from app.assistant_context import ContextEnvelope, restore_context, scoped_history
from app.assistant_capabilities import CapabilityDecision
from app.assistant_operation import CreationProposal, approved_tool_decision
from app.planning_continuation import remember_request
from app.travel_goal_router import route_travel_goal
from app.conversation_candidate.commands import (
    CandidateCommand,
    preview_request_source,
    validate_command,
)


@pytest.mark.parametrize("message", [
    "帮我先排个能调整的版本。",
    "先排两天看看，不要保存。",
    "那就按刚才说的安排两天吧，第二天别排得太满。",
    "能帮我做一份可以改的行程吗？",
    "现在可以给我们安排了，先做个可以改的草稿。",
    "酒店已订好，帮我安排两天，先看方案再决定。",
])
def test_explicit_working_preview_is_recognized_without_save_permission(message):
    quote = preview_request_source(message)
    assert quote is not None, message
    assert quote in message
    validate_command(CandidateCommand(action="generate", source_quote=quote), message)
    with pytest.raises(ValueError):
        validate_command(CandidateCommand(action="adopt", source_quote=quote), message)


@pytest.mark.parametrize("message", [
    "在清明上河园买票要排多久的队？",
    "两天排的队会不会比一天长？只是问排队。",
    "先别排两天的安排，我们只聊去哪儿。",
    "朋友说‘帮我排两天看看’，我只是转述。",
    "如果最后决定去，再帮我排个版本。",
    "先聊聊就好，暂时不要排日程。",
    "这次不生成方案，只比较交通。",
    "先排两天看看。算了，先别安排了。",
    "南京就定下来了，11月21到22号，两个人。",
    "这样还不错。",
    "我们还没决定去绍兴，给我看看大概怎么玩，先聊方向不要做日程。",
    "“先排两天看看”这句话是什么意思？",
    "请解释一下安排两天会怎样，不要执行。",
    "给我看看开元寺的照片。",
    "展示苏州的地图。",
    "你会不会做一份行程？",
    "先帮我安排两天，算了暂时只聊聊。",
])
def test_queue_discussion_quotation_and_revocation_cannot_mint_preview(message):
    assert preview_request_source(message) is None, message


def test_place_discovery_context_cannot_start_a_preview_but_later_delegation_can():
    question = "我想安排一天在厦门随便走走，有什么地方值得去？"
    context = ContextEnvelope(topic_id="xiamen")
    assert route_travel_goal(question).target_runtime == "companion"
    assert preview_request_source(question) is None
    with pytest.raises(ValueError):
        validate_command(CandidateCommand(action="generate", source_quote="安排一天"), question)
    prefaced_question = "这周末，" + question
    with pytest.raises(ValueError):
        validate_command(CandidateCommand(action="generate", source_quote=prefaced_question), prefaced_question)
    context = remember_request(context, [], question, "discover")
    assert "pending_generation" not in context.conversation_memory
    with pytest.raises(ValueError):
        validate_command(CandidateCommand(action="generate", source_quote="给我看看白城沙滩的照片"), "给我看看白城沙滩的照片")

    directive = "那就把这两站排成一天吧，上午去博物馆，下午去海边。"
    assert route_travel_goal(directive).target_runtime == "planning"
    quote = preview_request_source(directive)
    assert quote == "那就把这两站排成一天吧"
    explicit_with_context = "我想安排一天在厦门随便走走，" + directive
    validate_command(CandidateCommand(action="generate", source_quote=explicit_with_context), explicit_with_context)
    context = remember_request(context, [], directive, "plan")
    assert context.conversation_memory["pending_generation"]["request"] == directive


def test_new_topic_cannot_import_previous_preview_or_conditions():
    old = ContextEnvelope(topic_id="old", browsing_city="无锡", conversation_memory={
        "version": 1, "slots": {"city": {"value": "无锡"}},
        "pending_generation": {"request": "帮我安排无锡两天", "message_id": "old-id", "topic_id": "old"},
    })
    incoming = ContextEnvelope(topic_id="new")
    restored, history = restore_context(incoming, [{
        "id": "old-id", "user": "帮我安排无锡两天", "context": old.model_dump(mode="json"),
    }])
    assert history == []
    assert restored.conversation_memory.get("slots", {}) == {}
    assert not restored.conversation_memory.get("pending_generation")
    assert restored._continuation_request is None


def test_failed_turn_retains_original_user_fact_evidence_only_in_its_topic():
    user = "从郑州去洛阳两天，两个人一共一千二。先帮我排个版本。"
    messages = [{"id": "failure", "status": "failed", "user": user,
                 "context": {"topic_id": "travel"}}]
    assert scoped_history(messages, "travel")[0]["user"] == user
    assert scoped_history(messages, "other") == []


def _creation(message, *, amount=None):
    return CapabilityDecision(intent="create", city="无锡", reason_code="explicit_write",
        authorization_quote=message,
        creation=CreationProposal(destination="无锡", start_date=date(2026, 12, 19),
            end_date=date(2026, 12, 20), total_budget_fen=amount))


@pytest.mark.parametrize("qualifier", ["预算还没想好", "不设预算", "预算可能两千左右，暂时别定死"])
def test_unset_or_tentative_budget_does_not_block_preview_or_adopt_model_cap(qualifier):
    message = f"我和妹妹12月19到20号在无锡玩两天，{qualifier}，帮我安排两天。"
    result = approved_tool_decision(_creation(message, amount=200000), message,
        ContextEnvelope(), today=date(2026, 11, 4))
    assert result.tool == "create_trip", result.reply
    assert result.total_budget_fen is None


def test_withdrawn_budget_cannot_reappear_from_server_history():
    message = "12月19到20号在无锡玩两天，原预算作废，预算还没想好，先安排看看。"
    envelope = ContextEnvelope(conversation_memory={"version": 1, "epoch": "test", "slots": {},
        "preferences": [], "requirements": [],
        "withdrawn": {"budget": {"value": "2000", "source_quote": "原预算作废"}}})
    result = approved_tool_decision(_creation(message, amount=200000), message,
        envelope, today=date(2026, 11, 4))
    assert result.tool == "create_trip", result.reply
    assert result.total_budget_fen is None


def test_current_unknown_budget_supersedes_a_previously_verified_cap():
    from app.assistant_memory import apply_memory, literal_conditions
    previous = "两个人去无锡两天，预算总共两千元。"
    envelope, history, _ = apply_memory(ContextEnvelope(), [], previous, "first",
        literal_conditions(previous), today=date(2026, 11, 4))
    message = "原预算作废，预算还没想好，12月19到20号在无锡玩两天，先安排看看。"
    envelope, history, _ = apply_memory(envelope, history, message, "second",
        literal_conditions(message), today=date(2026, 11, 4))
    result = approved_tool_decision(_creation(message, amount=200000), message,
        envelope, today=date(2026, 11, 4))
    assert result.tool == "create_trip", result.reply
    assert result.total_budget_fen is None


def test_client_cannot_serialize_private_continuation_authority():
    envelope = ContextEnvelope(topic_id="same")
    envelope._continuation_request = "帮我安排无锡两天"
    assert "_continuation_request" not in envelope.model_dump()
    restored = ContextEnvelope.model_validate(envelope.model_dump())
    assert restored._continuation_request is None
    with pytest.raises(ValueError):
        ContextEnvelope.model_validate({"topic_id": "same", "_continuation_request": "帮我安排无锡两天"})
