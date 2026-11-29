import uuid
import json

import pytest
from fastapi.testclient import TestClient

from app.assistant_stream import emit
from app.companion_contracts import CompanionDraft
from app.companion_provider import ModelCompanionProvider
from app.main import app
from app.database import AssistantSession, session_factory


@pytest.mark.parametrize('incomplete', [False, True])
def test_stream_endpoint_commits_checked_turn_and_replay_is_idempotent(monkeypatch, incomplete):
    calls = []
    prefix = '可以先了解城市文化。'
    raw = prefix + '园林体验的共同点是' if incomplete else prefix
    async def generate(self, context, need):
        calls.append(context)
        emit("analysis_delta", delta="按当前问题整理体验。")
        emit("answer_delta", delta=raw)
        return CompanionDraft(analysis_summary="按当前问题整理体验。", response_text=raw)
    monkeypatch.setattr(ModelCompanionProvider, "generate", generate)
    if incomplete:
        from app import assistant_routes
        from app.assistant_capabilities import CapabilityDecision
        send_message = assistant_routes.send_message

        async def select_direct(*args):
            return CapabilityDecision(intent='direct', reason_code='stable_knowledge')

        async def send_with_selector(*args, **kwargs):
            return await send_message(*args, **kwargs, capability_selector=select_direct)

        monkeypatch.setattr(assistant_routes, 'send_message', send_with_selector)
    with TestClient(app) as client:
        # Empty-input session creation intentionally resumes the last unbound
        # conversation. This test needs its own identity, even on a reused DB.
        async def seed_session():
            async with session_factory() as db:
                row = AssistantSession(messages=[], applied_actions={})
                db.add(row)
                await db.commit()
                return str(row.id)
        session_id = client.portal.call(seed_session)
        session = client.post("/api/v1/assistant/sessions", json={"session_id": session_id}).json()
        url = f"/api/v1/assistant/sessions/{session['id']}/messages/stream"
        payload = {"message": "南京有什么文化体验？", "message_id": str(uuid.uuid4())}
        if incomplete:
            payload['context'] = {'version': 'assistant-context-v1', 'topic_id': 'incomplete-answer'}
        response = client.post(url, json=payload)
        assert response.headers["x-accel-buffering"] == "no"
        assert "text/event-stream" in response.headers["content-type"]
        events = [json.loads(frame[6:]) for frame in response.text.strip().split("\n\n") if frame.startswith("data: ")]
        delivery = [event for event in events if event['type'] in {'session_update', 'done', 'error'}]
        assert [event['type'] for event in delivery] == ['session_update', 'done']
        assert delivery[0]['phase'] == 'answer'
        assert delivery[0]['session']['messages'][0]['assistant'] == delivery[-1]['session']['messages'][0]['assistant']
        saved = events[-1]["session"]
        assert len(saved["messages"]) == 1
        turn = saved['messages'][0]
        result = turn['companion_result']
        assert result['analysis_summary']
        assert turn['assistant'] == result['response_text']
        if incomplete:
            assert turn['assistant'] == prefix + '\n\n这次只回答了一部分，可以重试。'
            assert result['status'] == 'needs_information'
            assert result['information_gaps'][0]['code'] == 'answer_incomplete'
            assert turn['execution_summary']['answer_status'] == 'partial'
            assert '园林体验的共同点是' not in response.text
        else:
            assert turn['assistant'] == prefix
            assert result['status'] == 'completed'
        # Reopen the persisted session through its normal compatibility endpoint.
        reloaded = client.post('/api/v1/assistant/sessions', json={'session_id': session_id})
        assert reloaded.status_code == 200
        assert reloaded.json()['messages'][0] == turn
        assert saved["latest_run_id"] is None
        assert saved['pending_action'] is None
        replay = client.post(url, json=payload)
        repeated = [json.loads(frame[6:]) for frame in replay.text.strip().split("\n\n") if frame.startswith("data: ")]
        assert [e["type"] for e in repeated] == ["status", "session_update", "done"]
        assert len(repeated[-1]["session"]["messages"]) == 1
        assert len(calls) == 1
        async def remove_session():
            async with session_factory() as db:
                await db.delete(await db.get(AssistantSession, uuid.UUID(session_id)))
                await db.commit()
        client.portal.call(remove_session)
