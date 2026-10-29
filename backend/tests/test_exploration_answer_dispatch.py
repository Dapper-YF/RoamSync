"""An advice label must not bypass the actual question and its conversation."""
import asyncio
from uuid import uuid4

import pytest

from app.assistant_capabilities import CapabilityDecision, _answer_leaf
from app.assistant_context import ContextEnvelope
from app.companion_contracts import CompanionResult, InformationNeed
from app.config import Settings
from app.travel_goal_router import route_travel_goal


@pytest.mark.parametrize('message,history', [
    ('你好呀，周末想找个地方慢慢逛，吃点好吃的，苏州适合放松吗？', []),
    ('有没有不太远的海边？', [{'user': '最近想出去散散心。', 'assistant': '可以先聊聊目的地。'}]),
    ('我感觉第二天有点累。', [{'user': '先讨论，不要修改安排。'}]),
    ('那我先休息吧。', [{'user': '还有哪里可以去？'}]),
])
def test_rest_focus_still_answers_current_question(monkeypatch, message, history):
    observed = []
    class Runtime:
        def __init__(self, reader, **kwargs):
            assert kwargs['approved_need'].general_knowledge_allowed
        async def run(self, **kwargs):
            observed.append(kwargs)
            return CompanionResult(response_text='针对当前问题的回答', goal_type='travel_chat',
                                   information_need=InformationNeed())
    monkeypatch.setattr('app.companion_runtime.CompanionRuntime', Runtime)
    bundle, status = asyncio.run(_answer_leaf(Settings(_env_file=None),
        CapabilityDecision(intent='direct', reason_code='stable_knowledge', advice_focus='rest'),
        message, history, ContextEnvelope(), None, None, None, uuid4(), uuid4(),
        route_travel_goal(message), referents=[]))
    assert status == 'complete'
    assert bundle['assistant'] == '针对当前问题的回答'
    assert len(observed) == 1
    assert observed[0]['message'] == message and observed[0]['messages'] == history
    assert observed[0]['read_tool_context']['capability_selection']['advice_focus'] == 'rest'
