"""Source rejection remains fail closed and publishes only finite diagnostics."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.assistant_capabilities import CapabilityDecision, ReadTask
from app.assistant_context import ContextEnvelope
from app.assistant_operation import OperationSourceError, approved_draft
from app.assistant_reliability import TurnDiagnostics
from app.assistant_turn import checked_planning_draft, semantic_turn


def decision(message, *, raw=None, intent='modify', operation='create_plan', names=()):
    return CapabilityDecision.model_validate({'intent':intent, 'reason_code':'explicit_write',
        'authorization_quote':message, 'planning_draft':{'primary_intent':operation,
            'operations':[{'operation':operation,'raw_text':raw or message,'activity_mentions':list(names)}],
            'confidence':1,'parser':'model','parser_version':'diagnostic-test'}})


@pytest.mark.parametrize('message,raw,intent,operation,names,code',[
    ('请生成候选','别的原文','modify','create_plan',(), 'operation_source_not_current'),
    ('请生成候选',None,'direct','create_plan',(), 'operation_decision_not_write'),
    ('请生成候选，请生成候选','请生成候选','modify','create_plan',(), 'operation_source_not_unique'),
    ('明天生成候选','生成候选','modify','create_plan',(), 'operation_source_qualifier_missing'),
    ('请生成候选',None,'modify','replan_trip',(), 'operation_source_not_affirmative'),
    ('请加入乙馆，甲馆保持不变',None,'modify','add_activity',('甲馆',), 'operation_target_not_affirmative'),
])
def test_operation_source_errors_keep_fixed_codes_and_valueerror_compatibility(message, raw, intent, operation, names, code):
    with pytest.raises(ValueError) as error:
        approved_draft(decision(message,raw=raw,intent=intent,operation=operation,names=names),message)
    assert isinstance(error.value,OperationSourceError) and error.value.code==code


def test_operation_diagnostic_has_no_rejected_raw_source():
    trip_id=uuid4()
    envelope=ContextEnvelope(read_trip_id=trip_id,action_target={'trip_id':trip_id,'expected_version':1,
        'operation':'plan_trip','authorization_message_id':uuid4()})
    item=decision('请生成候选',raw='do-not-save SDK URL secret')
    item._initial_generation_target=(str(trip_id),1)
    diagnostics=TurnDiagnostics('public-message-id')
    with pytest.raises(OperationSourceError):
        checked_planning_draft(item,'请生成候选',envelope,diagnostics)
    event=diagnostics.events[-1]
    assert event['code']=='operation_source_not_current'
    assert event['operation_types']==['create_plan'] and event['server_empty_target'] is True
    assert 'do-not-save' not in json.dumps(event)
    assert set(event)=={'stage','status','elapsed_ms','code','operation_types','server_empty_target'}


@pytest.mark.parametrize('independent',[False,True])
def test_turn_source_rejection_keeps_saved_state_and_completed_independent_read(monkeypatch,independent):
    async def run():
        trip_id,mid,old_run=uuid4(),uuid4(),uuid4()
        row=SimpleNamespace(id=uuid4(),trip_id=trip_id,latest_run_id=old_run,pending_action=None,
            messages=[],applied_actions={})
        db=AsyncMock();db.scalar.return_value=row
        message='请生成完整行程候选'
        incoming={'topic_id':'source-diagnostic','read_trip_id':str(trip_id),'action_target':{
            'trip_id':str(trip_id),'expected_version':1,'operation':'plan_trip','authorization_message_id':str(mid)}}
        snapshot=SimpleNamespace(counts_by_date={},item_count=0,
            selection_summary=lambda text:{'id':str(trip_id),'version':1,'destination':'成都'})
        monkeypatch.setattr('app.saved_trip_reads.load_saved_trip_read',AsyncMock(return_value=snapshot))
        async def selector(*args):
            item=decision(message,raw='different-model-source-do-not-save')
            item._initial_generation_target=(str(trip_id),1)
            if independent:item.read_tasks=[ReadTask(source_quote=message,capabilities=['itinerary'])]
            return item
        async def answer(*args,**kwargs):
            return {'assistant':'已保存日程仍为空。','read_tools':{'itinerary_read':{'status':'available'}},'place_cards':[]},'complete'
        monkeypatch.setattr('app.assistant_turn.answer_with_capabilities',answer)
        result,goal,metadata=await semantic_turn(db,row.id,message,mid,incoming,SimpleNamespace(owner=None),
            SimpleNamespace(saved_intentions_enabled=False),selector)
        stored=result.messages[-1]
        assert goal is None and metadata=={} and stored['run_id'] is None
        assert result.trip_id==trip_id and result.latest_run_id==old_run and result.pending_action is None
        assert stored['execution_summary']['answer_status']=='partial'
        assert stored['read_tools']['write_result']['status']=='not_applied'
        assert 'different-model-source' not in json.dumps(stored,ensure_ascii=False)
        if independent:
            assert '已保存日程仍为空' in stored['assistant']
            assert stored['read_tools']['itinerary_read']['status']=='available'
        else: assert '尚未开始生成' in stored['assistant'] and '授权' not in stored['assistant']
        event=next(e for e in stored['execution_summary']['events'] if e['stage']=='operation_source')
        assert event['code']=='operation_source_not_current' and event['server_empty_target']
        db.execute.assert_not_awaited()
    asyncio.run(run())
