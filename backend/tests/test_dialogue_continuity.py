"""Task continuity contracts, including interruptions unrelated to budget."""
import asyncio
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.assistant_capabilities import CapabilityDecision, validate_decision
from app.assistant_context import ContextEnvelope, restore_context
from app.assistant_memory import MemoryUpdate, apply_memory, literal_conditions
from app.assistant_operation import CreationProposal, approved_tool_decision
from app.assistant_recovery import retain_outcome, recovery_reply
from app.planning_continuation import (PreviewNeedsInput, remember_request,
    continuation_source, generation_authorization, resumable_request)
from app.conversation_candidate.commands import CandidateCommand


def interrupted(error=None):
    request = '帮我安排苏州两天'
    env = remember_request(ContextEnvelope(topic_id='t'), [], request, 'original')
    env, outcome = retain_outcome(env, request, 'original', error or PreviewNeedsInput('请确认出发日期。', fields=['start_date']))
    history = [{'id':'original', 'user':request, 'context':env.model_dump(mode='json')}]
    return env, history, outcome


@pytest.mark.parametrize('quote,amount', [('预算一共2000元','2000'), ('预算合计3500元','3500'), ('本次支出上限共计680元','680')])
@pytest.mark.parametrize('literal_value', [False, True])
def test_semantic_budget_is_verified_once_then_used_across_turns(quote, amount, literal_value):
    text = f'苏州两天，11月7日出发，{quote}'
    env, history, _ = apply_memory(ContextEnvelope(), [], text, 'q', [
        *literal_conditions(text), MemoryUpdate(field='budget', value=quote if literal_value else amount, source_quote=quote, budget_basis='trip_total'),
        MemoryUpdate(field='duration_days',value='2',source_quote='苏州两天'),
        MemoryUpdate(field='city',value='苏州',source_quote='苏州两天')], today=date(2026,10,29))
    slot = env.conversation_memory['slots']['budget']
    assert slot['amount_fen'] == int(amount)*100
    decision = CapabilityDecision(intent='create', reason_code='explicit_write', authorization_quote='帮我安排',
        creation=CreationProposal(destination='苏州'))
    tool = approved_tool_decision(decision, '包含住宿，往返车票另算', env, today=date(2026,10,29))
    assert tool.tool == 'create_trip' and tool.total_budget_fen == int(amount)*100


def test_known_per_person_budget_is_retained_without_demanding_a_total():
    from app.assistant_recovery import unresolved_budget
    text = '每人预算900元'
    env, history, _ = apply_memory(ContextEnvelope(), [], text, 'q', [
        MemoryUpdate(field='budget', value=text, source_quote=text, budget_basis='per_person')])
    history = [{'user':text, 'context':env.model_dump(mode='json')}]
    env, _, _ = apply_memory(env,history,'早上十点出发','q2',[])
    assert unresolved_budget(env, history) is None
    assert 'budget' not in env.conversation_memory['slots']
    assert any(item['source_quote'] == text for item in env.conversation_memory['requirements'])
    clarification = '总预算1800元'
    env, _, _ = apply_memory(env,history,clarification,'q3',literal_conditions(clarification))
    assert unresolved_budget(env,history) is None


@pytest.mark.parametrize('quote,value', [('每人预算2000元','2000'), ('预算每天2000元','2000'),
    ('住宿预算2000元','2000'), ('预算1000或2000元','2000'), ('预算一共2000元','3000'), ('预算一共2000美元','2000')])
def test_model_total_label_cannot_erase_basis_or_invent_amount(quote, value):
    env, _, _ = apply_memory(ContextEnvelope(), [], quote, 'q', [
        MemoryUpdate(field='budget',value=value,source_quote=quote,budget_basis='trip_total')])
    assert 'budget' not in env.conversation_memory['slots']


@pytest.mark.parametrize('answer', ['包含住宿，往返车票另算。','我们十一月七号出发。','选择刚才列出的第二家。'])
def test_semantic_followup_uses_original_request_not_a_keyword(answer):
    env, history, _ = interrupted()
    item = CapabilityDecision(intent='clarify', reason_code='missing_arguments', task_followup='resume',
        pending_request_id='original', followup_quote=answer)
    validate_decision(item,answer,history,env)
    source = continuation_source(env,history,answer)
    assert source == '帮我安排苏州两天'
    assert generation_authorization(CandidateCommand(action='generate',source_quote=source), answer,env,history) == source
    with pytest.raises(ValueError):
        generation_authorization(CandidateCommand(action='adopt',source_quote=source),answer,env,history)


def test_bound_task_owns_preview_source_without_a_second_model_echo():
    from app.planning_continuation import bind_followup
    env,history,_=interrupted()
    answer='步行就可以。'
    decision=CapabilityDecision(intent='create',reason_code='explicit_write',task_followup='resume',
        pending_request_id='original',followup_quote=answer,
        candidate_command=CandidateCommand(action='generate',source_quote='原任务的简称'))
    bind_followup(env,history,answer,decision)
    assert decision.candidate_command.source_quote==history[0]['user']
    assert generation_authorization(decision.candidate_command,answer,env,history)==history[0]['user']
    decision.candidate_command=CandidateCommand(action='adopt',source_quote=answer)
    with pytest.raises(ValueError):
        bind_followup(env,history,answer,decision)


def test_discussion_cancel_and_client_forgery_do_not_resume():
    env, history, _ = interrupted()
    validate_decision(CapabilityDecision(intent='direct',reason_code='stable_knowledge',task_followup='discuss'), '杭州怎么样？', history, env)
    assert continuation_source(env,history,'明天出发') is None
    client, _ = restore_context(env, [])
    assert not client.conversation_memory
    cancel = CapabilityDecision(intent='direct',reason_code='stable_knowledge',task_followup='cancel',pending_request_id='original',followup_quote='先取消吧')
    validate_decision(cancel,'先取消吧',history,env)
    assert not env.conversation_memory.get('pending_generation')


def test_topic_version_and_source_fences_remain_closed():
    env, history, _ = interrupted()
    assert resumable_request(env.model_copy(update={'topic_id':'other'}),history) is None
    pending = env.conversation_memory['pending_generation']
    pending.update(draft_id='draft',draft_version=2)
    assert resumable_request(env,history,{'draft_id':'draft','version':3}) is None
    pending['blocker']['kind']='version_conflict'
    assert resumable_request(env,history) is None


def test_non_budget_failure_retains_operation_and_truthful_receipt():
    env, history, outcome = interrupted(TimeoutError('provider timeout'))
    bundle,status = asyncio.run(recovery_reply(SimpleNamespace(),env,'帮我安排',outcome))
    assert status == 'failed' and bundle['read_tools']['write_result']['status'] == 'not_applied'
    assert env.conversation_memory['pending_generation']['request'] == history[0]['user']
    assert bundle['task_outcome']['next_step'] == 'retry_when_ready'
    assert bundle['task_outcome']['failure']['category'] == 'timeout'
    answer='那就继续试试'
    validate_decision(CapabilityDecision(intent='direct',reason_code='stable_knowledge',task_followup='resume',
        pending_request_id='original',followup_quote=answer),answer,history,env)
    assert continuation_source(env,history,answer) == history[0]['user']


def test_memory_update_reaches_contextual_answer_not_ack(monkeypatch):
    from app.assistant_turn import semantic_turn
    row=SimpleNamespace(id=uuid4(),trip_id=None,latest_run_id=None,pending_action=None,messages=[],applied_actions={})
    db=SimpleNamespace(scalar=AsyncMock(return_value=row),commit=AsyncMock(),rollback=AsyncMock())
    text='我喜欢园林和老街，不想走太多路。'
    async def selector(*args):
        return CapabilityDecision(intent='direct',reason_code='stable_knowledge',response_purpose='conditions_only',
            memory_updates=[MemoryUpdate(field='preferences',value='喜欢园林和老街',source_quote='我喜欢园林和老街')])
    async def answer(settings,decision,message,history,envelope,*args,**kwargs):
        assert envelope.conversation_memory['preferences']
        return {'assistant':'我们可以围绕园林和老街慢慢讨论，再决定如何减少步行。','context':envelope.model_dump(mode='json')},'complete'
    responder=AsyncMock(side_effect=answer)
    monkeypatch.setattr('app.assistant_turn.answer_with_capabilities',responder)
    result,_,_=asyncio.run(semantic_turn(db,row.id,text,uuid4(),{'topic_id':'t'},SimpleNamespace(owner=None),
        SimpleNamespace(saved_intentions_enabled=False),selector))
    responder.assert_awaited_once()
    assert '已更新这次聊天' not in result.messages[-1]['assistant']


def test_formal_interrupt_projects_only_the_conversation_run_and_original_version():
    from app.assistant_recovery import project_planning_outcome
    run=SimpleNamespace(id=uuid4(),trip_id=uuid4(),base_trip_version=3,status='awaiting_clarification',
        pending_interrupt={'kind':'clarification','questions':['需要调整哪一天？']},response_text='等待日期范围')
    env=ContextEnvelope(topic_id='formal')
    assert project_planning_outcome(env,[],run,3) == (env,None)
    history=[{'id':'request','user':'帮我调整安排','run_id':str(run.id)}]
    current,outcome=project_planning_outcome(env,history,run,3)
    assert outcome['formal_write']=='not_applied'
    assert resumable_request(current,history)['run_id']==str(run.id)
    stale,_=project_planning_outcome(env,history,run,4)
    assert resumable_request(stale,history) is None
    validate_decision(CapabilityDecision(intent='direct',reason_code='stable_knowledge',task_followup='cancel',
        pending_request_id='request',followup_quote='先取消这次调整'), '先取消这次调整', history,current)
    refreshed,_=project_planning_outcome(current,history,run,3)
    assert 'pending_generation' not in refreshed.conversation_memory


@pytest.mark.parametrize('text,start,end', [('早上9点开始，下午5点结束。',9,17),('上午10点开始，晚上8点结束',10,20)])
def test_explicit_periods_preserve_daily_window_evidence(text,start,end):
    from datetime import time
    from app.conversation_candidate.schedule_evidence import daily_window_source
    assert daily_window_source(text,time(start),time(end))
    assert not daily_window_source('博物馆上午10点开始，晚上8点结束',time(10),time(20))


def test_pending_window_question_gives_terse_answer_its_role():
    from datetime import time
    from app.conversation_candidate.schedule_evidence import daily_window_source
    text='上午十点到下午六点。'
    assert not daily_window_source(text,time(10),time(18))
    assert daily_window_source(text,time(10),time(18),answering_window=True)
    assert not daily_window_source('博物馆'+text,time(10),time(18),answering_window=True)
    assert not daily_window_source('如果'+text,time(10),time(18),answering_window=True)


def test_user_place_city_prefix_does_not_replace_identity_checks():
    from app.conversation_candidate.service import user_place_name
    assert user_place_name('宁波老外滩','宁波','那就换成老外滩。') == '老外滩'
    assert user_place_name('宁波市老外滩','宁波','不去老外滩') == '老外滩'  # polarity checked later
    assert user_place_name('上海老外滩','宁波','换成老外滩') == '上海老外滩'
    assert user_place_name('宁波老外滩','宁波','看看别处') == '宁波老外滩'


def test_budget_evidence_spanning_coverage_clauses_preserves_qualifiers():
    text='是两个人整趟旅行的总预算2000元，包括住宿，往返车票另算。'
    quote=text.rstrip('。')
    env,_,_=apply_memory(ContextEnvelope(),[],text,'q',[
        MemoryUpdate(field='budget',value='2000',source_quote=quote,budget_basis='trip_total')])
    assert env.conversation_memory['slots']['budget']['amount_fen']==200000
    negative='每人预算2000元，包括住宿'
    env,_,_=apply_memory(ContextEnvelope(),[],negative,'q',[
        MemoryUpdate(field='budget',value='2000',source_quote='预算2000元，包括住宿',budget_basis='trip_total')])
    assert 'budget' not in env.conversation_memory['slots']
