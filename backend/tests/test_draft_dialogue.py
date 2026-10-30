import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app import draft_dialogue


def session():
    return SimpleNamespace(id="s", pending_action={"presentation": {
        "prepared_id":"p", "presentation_hash":"h", "stops":[]}},
        messages=[{"id":"m", "user":"plan", "assistant":"receipt"}])


def setup(monkeypatch, row, answer="explanation"):
    provider = AsyncMock()
    provider.explain_execution.return_value = {"text":answer, "refs":["place_0"]}
    monkeypatch.setattr(draft_dialogue, "ModelCompanionProvider", lambda: provider)
    monkeypatch.setattr(draft_dialogue, "memory_prompt", lambda env: {})
    db = SimpleNamespace(scalar=AsyncMock(return_value=row), commit=AsyncMock(),
        rollback=AsyncMock(), refresh=AsyncMock())
    return db, provider


def test_model_failure_preserves_committed_candidate(monkeypatch):
    row = session()
    db, provider = setup(monkeypatch, row)
    provider.explain_execution.side_effect = RuntimeError("provider unavailable")
    result = asyncio.run(draft_dialogue.complete_draft_reply(db, row,
        message_id="m", message="plan", envelope=None))
    assert result is row and row.messages[0]["assistant"] == "receipt"
    assert row.messages[0]["dialogue_status"] == "failed"
    assert row.messages[0]["dialogue_failure"]["code"] == "RuntimeError"
    db.commit.assert_awaited_once()


def test_success_updates_only_response(monkeypatch):
    row = session()
    original = row.pending_action.copy()
    db, provider = setup(monkeypatch, row)
    asyncio.run(draft_dialogue.complete_draft_reply(db, row,
        message_id="m", message="plan", envelope=None))
    assert row.messages[0]["assistant"] == "explanation"
    assert row.pending_action == original
    db.commit.assert_awaited_once()


def test_new_message_prevents_late_overwrite(monkeypatch):
    row = session()
    fresh = session()
    fresh.messages.append({"id":"new", "assistant":"new response"})
    db, provider = setup(monkeypatch, fresh)
    asyncio.run(draft_dialogue.complete_draft_reply(db, row,
        message_id="m", message="plan", envelope=None))
    assert fresh.messages[0]["assistant"] == "receipt"
    assert fresh.messages[1]["assistant"] == "new response"


def test_changed_publication_prevents_late_overwrite(monkeypatch):
    row, fresh = session(), session()
    fresh.pending_action["presentation"]["prepared_id"] = "new"
    db, provider = setup(monkeypatch, fresh)
    asyncio.run(draft_dialogue.complete_draft_reply(db, row,
        message_id="m", message="plan", envelope=None))
    assert fresh.messages[0]["assistant"] == "receipt"


def test_mixed_read_kept(monkeypatch):
    row = session()
    db, provider = setup(monkeypatch, row)
    asyncio.run(draft_dialogue.complete_draft_reply(db, row,
        message_id="m", message="plan", envelope=None,
        read_bundle={"assistant":"Independent verified query"}))
    assert row.messages[0]["assistant"] == "explanation\n\nIndependent verified query"


def test_cancellation_does_not_write(monkeypatch):
    import pytest
    row = session()
    db, provider = setup(monkeypatch, row)
    provider.explain_execution.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(draft_dialogue.complete_draft_reply(db, row,
            message_id="m", message="plan", envelope=None))
    assert row.messages[0]["assistant"] == "receipt"
    db.scalar.assert_not_awaited()


def test_evidence_claims():
    import pytest
    from app.draft_dialogue_contract import ExecutionExplanation, validate_explanation
    outcome = {"facts":{"place_0":{"text":"拙政园", "kind":"scheduled_place"}}}
    good = ExecutionExplanation(response_text="可以围绕{{place_0}}慢慢看，累了就休息。", evidence_refs=["place_0"])
    assert "拙政园" in validate_explanation(good, outcome, "园林")['text']
    for text, refs in [("{{place_9}}",["place_9"]), ("{{place_0}}保证省力",["place_0"]),
        ("{{place_0}}只需30分钟",["place_0"]), ("已保存{{place_0}}",["place_0"]),
        ("拙政园和{{place_0}}",["place_0"])]:
        with pytest.raises(ValueError):
            validate_explanation(ExecutionExplanation(response_text=text,evidence_refs=refs),outcome,"")


def test_negative_guarantee_is_not_a_guarantee():
    from app.draft_dialogue_contract import ExecutionExplanation, validate_explanation
    outcome={"facts":{"place_0":{"text":"拙政园","kind":"scheduled_place"}}}
    result=validate_explanation(ExecutionExplanation(response_text="{{place_0}}的步行负担还不能保证，需要核实。",evidence_refs=["place_0"]),outcome,"")
    assert "不能保证" in result['text']


def test_provider_repairs_once_and_never_accepts_unbound_values(monkeypatch):
    import json
    from app import companion_provider as module
    from app.companion_provider import ModelCompanionProvider
    client=SimpleNamespace(close=AsyncMock())
    monkeypatch.setattr(module,'build_model_client',lambda settings:client)
    outputs=["{{place_0}}只需30分钟。", "可以围绕{{place_0}}慢慢看，累了就休息。"]
    calls=[]
    async def create(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text=json.dumps({'response_text':outputs.pop(0),'evidence_refs':['place_0']}))
    monkeypatch.setattr(module,'create_model_response',create)
    result=asyncio.run(ModelCompanionProvider().explain_execution(message='园林',history=[],conditions={},outcome={'facts':{'place_0':{'text':'拙政园','kind':'scheduled_place'}}}))
    assert result['attempts']==2 and len(calls)==2
    assert 'unbound_execution_claim' in calls[1]['instructions']
    assert '30' not in result['text']
    client.close.assert_awaited_once()


def test_bad_sentence_does_not_discard_grounded_explanation():
    from app.draft_dialogue_contract import ExecutionExplanation, validate_explanation
    outcome={'facts':{'place_0':{'text':'拙政园','kind':'scheduled_place'}}}
    result=validate_explanation(ExecutionExplanation(response_text='预算2000元肯定够。可以围绕{{place_0}}慢慢看，累了就休息。',evidence_refs=['place_0']),outcome,'园林')
    assert '2000' not in result['text'] and '拙政园' in result['text']
    assert result['rejected_codes'] == ['unbound_execution_fact']
