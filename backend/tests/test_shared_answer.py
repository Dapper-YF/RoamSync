import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app import shared_answer as stage
from app.companion_contracts import CompanionDraft

def row():
    return SimpleNamespace(id='s',pending_action={'presentation':{'prepared_id':'p','presentation_hash':'h','stops':[]}},messages=[{'id':'m','assistant':'receipt'}])

@pytest.mark.parametrize('mode',['success','failure','new_message','new_version','cancelled'])
def test_delivery(monkeypatch,mode):
    published=row(); fresh=row()
    provider=SimpleNamespace(generate=AsyncMock(return_value=CompanionDraft(response_text='可以把园林和小吃作为这次的重点。')))
    if mode=='failure': provider.generate.side_effect=TimeoutError()
    if mode=='new_message': fresh.messages.append({'id':'n','assistant':'later'})
    if mode=='new_version': fresh.pending_action['presentation']['presentation_hash']='new'
    if mode=='cancelled': fresh.messages[0]['dialogue_status']='cancelled'
    monkeypatch.setattr(stage,'ModelCompanionProvider',lambda:provider)
    monkeypatch.setattr(stage,'memory_prompt',lambda e:{})
    db=SimpleNamespace(rollback=AsyncMock(),scalar=AsyncMock(return_value=fresh),commit=AsyncMock(),refresh=AsyncMock())
    result=asyncio.run(stage.complete_candidate_answer(db,published,message_id='m',message='生成两天',envelope=None))
    provider.generate.assert_awaited_once()
    assert result.pending_action==fresh.pending_action
    assert fresh.messages[0]['assistant']==('可以把园林和小吃作为这次的重点。' if mode=='success' else '候选已提交，尚未正式保存；这次对话回答未完成，候选仍可查看和修改。' if mode=='failure' else 'receipt')
    if mode=='failure': assert fresh.messages[0]['dialogue_status']=='failed'

def test_source_separation():
    c=stage.completed_context('生成两天',[{'user':'少走路','assistant':'建议虎丘'}],{}, {'stops':[]})
    assert c.travel_goal.mutation_requested is False
    assert c.current_message == '生成两天'
    h=c.read_tool_context['completed_execution']
    assert h['facts']['saved'] is False
    assert h['history'][0]=={'user_statement':'少走路'}
    assert h['historical_assistant_claims_are_not_execution_evidence'] is True
