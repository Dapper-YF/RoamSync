import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.assistant_capabilities import CapabilityDecision, CapabilityContractError, select_capabilities
from app.assistant_context import ContextEnvelope
from app.assistant_selection_contract import scope_candidate_schema,validate_wire_selection
from app.assistant_selection_repair import representation_repair
from test_candidate_commands import plan

TEXT='请生成成都11月9日一日候选，人民公园和宽窄巷子，10:00到18:00游玩，中午留一小时午餐，步行为主。不要保存。'


@pytest.mark.parametrize('message,seconds',[
    ('请生成成都三日游候选，明天开始，预算1200元，先不要保存',60),
    ('成都三日游可以怎么玩，先聊聊不用规划',30),
    ('请生成成都一日候选，明天开始，先不要保存',30)])
def test_full_multi_day_candidate_has_generation_budget_without_expanding_read_deadline(monkeypatch,message,seconds):
    import app.assistant_capabilities as module
    from app.config import Settings
    deadlines=[]
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,'build_model_client',lambda settings:Client())
    async def respond(*args,**kwargs):
        # This test measures deadline selection, not acceptance of prose in
        # place of an explicitly requested working candidate.
        return SimpleNamespace(status='completed',output_text=json.dumps({'intent':'clarify','reason_code':'missing_arguments','clarification':'请确认缺失条件。'}))
    async def bounded(operation,*,stage,limit=None):
        deadlines.append((stage,limit));return await operation()
    monkeypatch.setattr(module,'create_model_response',respond)
    monkeypatch.setattr(module,'bounded_call',bounded)
    asyncio.run(select_capabilities(Settings(_env_file=None),message,[],ContextEnvelope()))
    assert deadlines==[('selection',seconds)]


@pytest.mark.parametrize('failure,count', [('connection',2),('timeout',2),('network_signal',2),('persistent_signal',2),('authentication',1),('filtered',1),('business',1),('persistent_connection',2)])
def test_transport_reconnect_is_identical_bounded_and_never_retries_rejection(monkeypatch,failure,count):
    import httpx
    import openai
    import app.assistant_capabilities as module
    from app.config import Settings
    from app.assistant_reliability import active_turn,TurnDiagnostics
    from app.assistant_stream import stream_sink
    request=httpx.Request('POST','https://provider.invalid')
    errors={
        'connection':openai.APIConnectionError(request=request),
        'persistent_connection':openai.APIConnectionError(request=request),
        'timeout':openai.APITimeoutError(request=request),
        'authentication':openai.AuthenticationError('rejected',response=httpx.Response(401,request=request),body=None),
        'filtered':ValueError('filtered_output'),'business':CapabilityContractError('invalid_scope'),
        'network_signal':ValueError('incomplete_selection'),'persistent_signal':ValueError('incomplete_selection'),
    }
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,'build_model_client',lambda settings:Client())
    calls=[];events=[];turn=TurnDiagnostics('transport-test')
    async def respond(*args,**kwargs):
        calls.append(deepcopy(kwargs))
        if failure in {'network_signal','persistent_signal'} and (len(calls)==1 or failure=='persistent_signal'):
            return SimpleNamespace(status='incomplete',output_text='',finish_reason='network_error')
        if len(calls)==1 or failure=='persistent_connection':raise errors[failure]
        return SimpleNamespace(status='completed',output_text=json.dumps({'intent':'direct','reason_code':'stable_knowledge'}))
    monkeypatch.setattr(module,'create_model_response',respond)
    async def run():
        token=active_turn.set(turn);sink=stream_sink.set(events.append)
        try:return await select_capabilities(Settings(_env_file=None),'成都是什么样的城市',[],ContextEnvelope())
        finally:active_turn.reset(token);stream_sink.reset(sink)
    if failure in {'connection','timeout','network_signal'}:
        assert asyncio.run(run()).intent=='direct'
    else:
        with pytest.raises(type(errors[failure])):asyncio.run(run())
    assert len(calls)==count
    if count==2:
        assert calls[0]==calls[1]
        assert len([e for e in turn.events if e['stage']=='selection_transport'])==1
        assert events==[{'type':'status','message':'连接短暂中断，正在重新连接…'}]
    else:assert not events


def invalid_proposal():
    proposal=plan().model_dump(mode='json')
    proposal['days'][0]['items'][2].update(start_time='13:00',end_time='18:00')
    proposal['days'].append({'day_index':1,'title':'占位','items':[]})
    return {'intent':'create','reason_code':'explicit_write','city':'成都',
        'authorization_quote':'请生成成都11月9日一日候选',
        'candidate_command':{'action':'generate','source_quote':'请生成成都11月9日一日候选','plan':proposal}}


def errors(raw):
    with pytest.raises(ValidationError) as error:
        CapabilityDecision.model_validate(raw)
    return error.value.errors(include_input=False,include_context=False,include_url=False)


def duplicated_operation_metadata():
    metadata={'confidence':1,'parser':'model','parser_version':'v1'}
    return {'intent':'modify','reason_code':'explicit_write',
        'authorization_quote':'请生成完整行程候选，先预览，不要保存',
        'planning_draft':{'primary_intent':'create_plan',**metadata,'operations':[
            {'operation':'create_plan','raw_text':'请生成完整行程候选，先预览，不要保存',
             'constraints':{'budget_must_not_increase':True},**metadata}]}}


def empty_trip_target():
    import uuid
    trip_id=uuid.UUID(int=19)
    return ContextEnvelope(read_trip_id=trip_id,action_target={'trip_id':trip_id,
        'expected_version':1,'operation':'plan_trip','authorization_message_id':uuid.UUID(int=20)})


def test_duplicate_operation_metadata_repairs_only_exact_redundant_parent_values():
    raw=duplicated_operation_metadata();before=deepcopy(raw)
    expected,kind,_=representation_repair(raw,errors(raw),'请生成完整行程候选，先预览，不要保存',ContextEnvelope())
    assert kind=='duplicate_operation_metadata' and raw==before
    wanted=deepcopy(raw)
    for field in ('confidence','parser','parser_version'):
        wanted['planning_draft']['operations'][0].pop(field)
    assert expected==wanted
    assert CapabilityDecision.model_validate(expected).planning_draft.primary_intent=='create_plan'


@pytest.mark.parametrize('case',['different','different_type','missing_parent','invalid_parent','boolean_confidence',
    'unknown_child','unknown_root','invalid_constraint','other_error','read_intent'])
def test_duplicate_operation_metadata_does_not_repair_unknown_or_semantic_errors(case):
    raw=duplicated_operation_metadata();draft=raw['planning_draft'];operation=draft['operations'][0]
    if case=='different':operation['confidence']=.9
    if case=='different_type':operation['confidence']=1.0
    if case=='missing_parent':draft.pop('parser')
    if case=='invalid_parent':draft['parser']=operation['parser']='unknown'
    if case=='boolean_confidence':draft['confidence']=operation['confidence']=True
    if case=='unknown_child':operation['unknown_authority']='save now'
    if case=='unknown_root':raw['unknown_authority']='save now'
    if case=='invalid_constraint':operation['constraints']['max_walking_minutes']=-1
    if case=='other_error':operation['operation']='unknown-operation'
    if case=='read_intent':raw['intent']='direct'
    assert representation_repair(raw,errors(raw),'请生成完整行程候选，先预览，不要保存',ContextEnvelope()) is None


@pytest.mark.parametrize('change',['none','constraint','operation','authority'])
def test_duplicate_metadata_requires_one_exact_model_repair_without_redecision(monkeypatch,change):
    import app.assistant_capabilities as module
    from app.config import Settings
    raw=duplicated_operation_metadata()
    message=raw['authorization_quote']
    expected=representation_repair(raw,errors(raw),message,ContextEnvelope())[0]
    if change=='constraint':expected['planning_draft']['operations'][0]['constraints']['budget_must_not_increase']=False
    if change=='operation':expected['planning_draft']['operations'][0]['operation']='replan_trip'
    if change=='authority':expected['authorization_quote']='保存'
    calls=[]
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,'build_model_client',lambda settings:Client())
    async def respond(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text=json.dumps(raw if len(calls)==1 else expected))
    monkeypatch.setattr(module,'create_model_response',respond)
    async def run():
        return await select_capabilities(Settings(_env_file=None),message,[],empty_trip_target(),
            {'id':str(empty_trip_target().read_trip_id),'version':1,
             'destination':'成都','content_state':'pending_generation'})
    if change!='none':
        with pytest.raises(CapabilityContractError,match='selection_repair_changed_decision'):
            asyncio.run(run())
    else:
        decision=asyncio.run(run())
        assert decision.intent=='modify' and decision.planning_draft.primary_intent=='create_plan'
    assert len(calls)==2
    repair=json.loads(calls[1]['input_text'])
    assert repair['invalid_selection']==raw
    assert repair['protocol_error']=='duplicate_operation_metadata'


@pytest.mark.parametrize('case',['valid','nonempty','missing_target','different_target','stale_version',
    'wrong_operation','non_create_plan','negated','hypothetical','read_only','untrusted_marker'])
def test_generate_first_preview_requires_captured_empty_trip_and_exact_current_target(monkeypatch,case):
    import app.assistant_capabilities as module
    from app.config import Settings
    raw=duplicated_operation_metadata()
    for field in ('confidence','parser','parser_version'):
        raw['planning_draft']['operations'][0].pop(field)
    env=empty_trip_target()
    summary={'id':str(env.read_trip_id),'version':1,'destination':'成都','content_state':'pending_generation'}
    if case=='nonempty':summary.pop('content_state')
    if case=='missing_target':env=env.model_copy(update={'action_target':None})
    if case=='different_target':summary['id']='different-trip'
    if case=='stale_version':summary['version']=2
    if case=='wrong_operation':env=env.model_copy(update={'action_target':env.action_target.model_copy(update={'operation':'accept_plan'})})
    if case=='non_create_plan':
        raw['planning_draft']['primary_intent']=raw['planning_draft']['operations'][0]['operation']='replan_trip'
    if case=='negated':raw['authorization_quote']='不要生成完整行程候选'
    if case=='hypothetical':raw['authorization_quote']='如果生成完整行程候选会怎样'
    if case=='read_only':raw['intent']='direct'
    if case=='untrusted_marker':raw['_initial_generation_target']=[summary['id'],1]
    message=raw['authorization_quote']
    raw['planning_draft']['operations'][0]['raw_text']=message
    class Client:
        async def close(self):pass
    monkeypatch.setattr(module,'build_model_client',lambda settings:Client())
    async def respond(*args,**kwargs):
        return SimpleNamespace(status='completed',output_text=json.dumps(raw))
    monkeypatch.setattr(module,'create_model_response',respond)
    async def run():return await select_capabilities(Settings(_env_file=None),message,[],env,summary)
    if case in {'untrusted_marker','negated','hypothetical'}:
        with pytest.raises(ValidationError):asyncio.run(run())
    else:
        decision=asyncio.run(run())
        assert (decision.intent=='modify')==(case=='valid')
        if case=='valid':
            assert '_initial_generation_target' not in decision.model_dump()
            assert module.validate_decision(decision,message,[],env).intent=='modify'
            stale=env.model_copy(update={'action_target':env.action_target.model_copy(update={'expected_version':2})})
            assert module.validate_decision(decision,message,[],stale).intent=='direct'


def test_exact_duplicate_item_in_the_day_container_has_one_lossless_representation_repair():
    proposal=plan().model_dump(mode='json')
    duplicate=deepcopy(proposal['days'][0]['items'][-1])
    proposal['days'].append(duplicate)
    raw={'intent':'create','reason_code':'explicit_write','candidate_command':{
        'action':'generate','source_quote':'请生成成都11月9日一日候选','plan':proposal}}
    repaired=representation_repair(raw,errors(raw),TEXT,ContextEnvelope())
    assert repaired and repaired[0]['candidate_command']['plan']['days']==proposal['days'][:1]
    changed=deepcopy(raw);changed['candidate_command']['plan']['days'][-1]['name']='另一个未知地点'
    assert representation_repair(changed,errors(changed),TEXT,ContextEnvelope()) is None
    assert representation_repair(raw,errors(raw),'请生成候选，天数未定',ContextEnvelope()) is None


def test_generation_reuses_its_complete_verified_parent_source_without_creating_adoption_authority():
    from app.assistant_capabilities import validate_decision
    full='请生成成都11月9日一日候选，人民公园和宽窄巷子，10:00到18:00游玩，中午留一小时午餐，步行为主。不要保存。'
    child=full[full.index('人民公园'):]
    decision=CapabilityDecision(intent='create',reason_code='explicit_write',city='成都',authorization_quote=full,
        candidate_command={'action':'generate','source_quote':child,'plan':plan().model_dump(mode='json')})
    result=validate_decision(decision,full,[],ContextEnvelope())
    assert result.intent=='create' and result.candidate_command.source_quote==full
    assert decision.candidate_command.source_quote==child
    denied='如果'+full
    result=validate_decision(decision.model_copy(update={'authorization_quote':denied}),denied,[],ContextEnvelope())
    assert result.candidate_command is None


def test_read_task_field_name_used_as_intent_has_only_exact_read_container_repair():
    raw={'intent':'read_tasks','reason_code':'stable_knowledge',
        'read_tasks':[{'source_quote':'查个园位置','capabilities':['poi'],'names':['个园']}]}
    expected,kind,_=representation_repair(raw,errors(raw),'查个园位置',ContextEnvelope())
    assert kind=='read_container_namespace' and expected=={**raw,'intent':'lookup'}
    unsafe={**raw,'authorization_quote':'查个园位置'}
    assert representation_repair(unsafe,errors(unsafe),'查个园位置',ContextEnvelope()) is None


def test_numeric_memory_value_is_an_explicit_representation_repair_only():
    raw={'intent':'direct','reason_code':'explicit_write','response_purpose':'conditions_only',
        'memory_updates':[{'field':'party_size','value':1,'source_quote':'我一个人去','scope':'trip'}]}
    expected,kind,_=representation_repair(raw,errors(raw),'我一个人去',ContextEnvelope())
    assert kind=='memory_scalar_representation'
    assert expected['memory_updates']==[{**raw['memory_updates'][0],'value':'1'}]


def test_duplicate_day_in_explicit_inherited_request_uses_scoped_literal_day_count():
    raw=invalid_proposal()
    expected,_,_=representation_repair(raw,errors(raw),'按刚才全部要求重新生成候选',ContextEnvelope(),[{'user':TEXT}])
    assert len(expected['candidate_command']['plan']['days'])==1
    assert representation_repair(raw,errors(raw),'重新生成候选',ContextEnvelope(),[{'user':TEXT}]) is None


def test_only_two_exact_redundant_envelope_clocks_can_be_explicitly_repaired():
    raw=invalid_proposal();raw['candidate_command'].update(start_time='10:00',end_time='18:00')
    raw['candidate_command']['plan']['days'][0]['items'][2].pop('start_time')
    raw['candidate_command']['plan']['days'][0]['items'][2].pop('end_time')
    schema=CapabilityDecision.model_json_schema();scope_candidate_schema(schema,None)
    with pytest.raises(ValidationError) as error:
        validate_wire_selection(raw,schema)
    expected,kind,_=representation_repair(raw,error.value.errors(include_input=False,include_context=False,include_url=False),TEXT,ContextEnvelope())
    assert kind=='redundant_candidate_clock_representation'
    assert 'start_time' not in expected['candidate_command'] and 'end_time' not in expected['candidate_command']
    assert len(expected['candidate_command']['plan']['days'])==1
    raw['candidate_command']['start_time']='09:00'
    assert representation_repair(raw,error.value.errors(include_input=False,include_context=False,include_url=False),TEXT,ContextEnvelope()) is None


def test_day_count_withdrawal_or_unrelated_inheritance_does_not_revive_history():
    from app.assistant_selection_contract import known_day_count
    env=ContextEnvelope(conversation_memory={'slots':{},'withdrawn':{'duration_days':{'state':'unknown'}}})
    assert known_day_count('按刚才全部要求生成候选',env,[{'user':'请安排两天'}]) is None
    assert known_day_count('沿用刚才的地点，天数还没定',ContextEnvelope(),[{'user':'安排两天'}]) is None
    assert known_day_count('不玩两天，天数还没定',ContextEnvelope(),[]) is None
    assert known_day_count('沿用刚才地点',ContextEnvelope(),[{'user':'安排两天'}]) is None


def test_daily_window_source_cannot_borrow_independent_venue_times_or_cancelled_window():
    from app.conversation_candidate.schedule_evidence import daily_window_source
    from datetime import time
    assert daily_window_source('10:00到18:00游玩',time(10),time(18))
    assert daily_window_source('每天9点出发，18点结束',time(9),time(18))
    assert not daily_window_source('甲馆9点预约，乙馆18点闭馆',time(9),time(18))
    assert not daily_window_source('按刚才全部要求生成候选',time(10),time(18),
        [{'user':'10点到18点游玩'},{'user':'取消游玩时间窗口'}])
    assert not daily_window_source('如果10点到18点游玩',time(10),time(18))
    assert not daily_window_source('不要9点到18点游玩，请生成候选',time(9),time(18))
    assert not daily_window_source('沿用刚才时间要求',time(9),time(18),[
        {'user':'9点到18点游玩'},{'user':'每天10点出发，17点结束'}])
    assert daily_window_source('09:00出发18:00前结束',time(9),time(18))


def test_proposed_clock_and_empty_duplicate_need_explicit_exact_repair():
    raw=invalid_proposal();before=deepcopy(raw)
    result=representation_repair(raw,errors(raw),TEXT,ContextEnvelope())
    expected,kind,_=result
    assert raw==before and kind=='candidate_representation'
    assert len(expected['candidate_command']['plan']['days'])==1
    item=expected['candidate_command']['plan']['days'][0]['items'][2]
    assert 'start_time' not in item and 'end_time' not in item
    assert item['duration_minutes']==90
    assert expected['authorization_quote']==raw['authorization_quote']
    CapabilityDecision.model_validate(expected)


@pytest.mark.parametrize('case',['user_duration','user_window','user_start','mislabeled_user_duration','meal','unknown','nonempty_duplicate','adopt'])
def test_representation_repair_cannot_drop_user_or_unknown_semantics(case):
    raw=invalid_proposal();item=raw['candidate_command']['plan']['days'][0]['items'][2]
    text=TEXT
    if case=='user_duration':
        item.update(duration_source='user_explicit',source_quote='宽窄巷子90分钟')
    if case=='user_window':
        text+='宽窄巷子13:00到18:00。'
    if case=='user_start':
        text+='13点到宽窄巷子。'
    if case=='mislabeled_user_duration':
        text+='宽窄巷子停留60分钟。'
    if case=='meal':
        item.update(kind='meal',name='午餐')
    if case=='unknown':
        raw['candidate_command_note']='下午必须保留用户额外限制'
    if case=='nonempty_duplicate':
        raw['candidate_command']['plan']['days'][1]['items']=[deepcopy(item)]
    if case=='adopt':
        raw['candidate_command']['action']='adopt'
    assert representation_repair(raw,errors(raw),text,ContextEnvelope()) is None


def test_historical_target_timing_also_disqualifies_clock_repair():
    raw=invalid_proposal()
    assert representation_repair(raw,errors(raw),TEXT,ContextEnvelope(),
        [{'user':'宽窄巷子13点到15点预约'}]) is None


def test_allocation_label_cannot_erase_literal_user_duration():
    from app.conversation_candidate.service import resolve_plan
    text='请生成一日候选，人民公园参观70分钟，宽窄巷子停留90分钟，中午留一小时午餐'
    proposal=plan().model_copy(deep=True)
    proposal.days[0].items[0].source_quote='人民公园'
    with pytest.raises(ValueError,match='本次明确要求'):
        asyncio.run(resolve_plan(proposal,'成都',None,[],text))


def test_virtual_lunch_window_label_preserves_requested_meal_duration():
    from app.conversation_candidate.service import resolve_plan
    proposal=plan().model_copy(deep=True)
    item=proposal.days[0].items[1]
    item.kind='free_window';item.name='午餐窗口';item.source_quote='中午留一小时午餐';item.duration_minutes=60
    proposal.days[0].items=[item]
    result=asyncio.run(resolve_plan(proposal,'成都',None,[],'中午留一小时午餐'))
    assert result.days[0].items[0].duration_minutes==60


def test_action_specific_wire_fields_reject_even_empty_unavailable_wrappers():
    schema=CapabilityDecision.model_json_schema();scope_candidate_schema(schema,{'candidate':{}})
    for action,extra in [('modify',{'source_refs':{}}),('adopt',{'plan':None}),('discard',{'patches':[]})]:
        raw={'intent':'modify','reason_code':'explicit_write','candidate_command':{
            'action':action,'source_quote':'本次原文',**({'patches':[]} if action=='modify' else {}),**extra}}
        with pytest.raises(ValidationError):
            validate_wire_selection(raw,schema)


def test_new_trip_wire_cannot_adopt_or_accept_a_missing_plan():
    schema=CapabilityDecision.model_json_schema();scope_candidate_schema(schema,None)
    for command in [{'action':'adopt','source_quote':'保存'},{'action':'generate','source_quote':'生成','plan':None}]:
        with pytest.raises(ValidationError):
            validate_wire_selection({'intent':'create','reason_code':'explicit_write','candidate_command':command},schema)


@pytest.mark.parametrize('alter_quantity',[False,True])
def test_one_model_repair_revalidates_exact_allowed_changes(monkeypatch,alter_quantity):
    import app.assistant_capabilities as module
    from app.config import Settings
    raw=invalid_proposal()
    expected=representation_repair(raw,errors(raw),TEXT,ContextEnvelope())[0]
    if alter_quantity:
        expected['candidate_command']['plan']['days'][0]['items'][0]['duration_minutes']=130
    calls=[]
    class Client:
        async def close(self):
            pass
    monkeypatch.setattr(module,'build_model_client',lambda settings:Client())
    async def respond(*args,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status='completed',output_text=json.dumps(raw if len(calls)==1 else expected))
    monkeypatch.setattr(module,'create_model_response',respond)
    async def run():
        return await select_capabilities(Settings(_env_file=None),TEXT,[],ContextEnvelope())
    if alter_quantity:
        with pytest.raises(CapabilityContractError,match='selection_repair_changed_decision'):
            asyncio.run(run())
    else:
        decision=asyncio.run(run())
        assert decision.candidate_command and len(decision.candidate_command.plan.days)==1
    assert len(calls)==2
    assert json.loads(calls[1]['input_text'])['invalid_selection']==raw
