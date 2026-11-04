"""A rejected decision keeps only separately source-verified user facts."""
import asyncio
from datetime import date, time
import json
from types import SimpleNamespace
import pytest

from app import assistant_capabilities as selector
from app.assistant_context import ContextEnvelope
from app.assistant_memory import apply_memory
from app.conversation_candidate.schedule_evidence import daily_window_source


def test_failed_selection_preserves_source_checked_facts_without_a_plan(monkeypatch):
    message='我们两个人从郑州去洛阳玩两天，先帮我安排一下。'
    raw={'intent':'invalid_decision', 'memory_updates':[
        {'field':'city','value':'洛阳','source_quote':'从郑州去洛阳玩两天','scope':'trip'},
        {'field':'party_size','value':'2','source_quote':'我们两个人','scope':'trip'},
        # A schema-valid but ungrounded fact must still be rejected.
        {'field':'budget','value':'999','source_quote':'预算999元','scope':'trip'},
        {'field':'city','value':'上海','source_quote':'洛阳','scope':'trip'},
    ]}
    calls=[]
    async def close(): pass
    async def generate(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text=json.dumps(raw))
    monkeypatch.setattr(selector,'build_model_client',lambda _:SimpleNamespace(close=close))
    monkeypatch.setattr(selector,'create_model_response',generate)
    env=ContextEnvelope()
    with pytest.raises(ValueError) as raised:
        asyncio.run(selector.select_capabilities(SimpleNamespace(planner_model='test'),message,[],env))
    facts=raised.value.condition_updates
    updated,_,_=apply_memory(env,[],message,'failed-turn',facts,today=date(2026,11,4))
    slots=updated.conversation_memory['slots']
    assert slots['city']['value']=='洛阳' and slots['party_size']['value']==2
    assert 'budget' not in slots
    assert not updated.conversation_memory.get('candidate')
    assert len(calls)==1  # No new extraction/reviewer/retry stage.


@pytest.mark.parametrize('quote,end',[
    ('每天十点以后出门，晚上九点前结束',21),
    ('每天十点后再出门，晚上八点前回酒店',20),
])
def test_daily_departure_and_return_role_is_distinct_from_venue_hours(quote,end):
    assert daily_window_source(quote,time(10),time(end))
    assert daily_window_source('博物馆'+quote,time(10),time(end)) is None
    assert daily_window_source('如果'+quote,time(10),time(end)) is None
    assert daily_window_source('其他按刚才说的',time(10),time(end),[{'user':quote}])
