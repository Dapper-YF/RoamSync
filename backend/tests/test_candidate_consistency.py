import pytest
from types import SimpleNamespace
from app.conversation_candidate.dialogue import ambiguity_question,evidence_question,read_facts
from app.conversation_candidate.edit_effect import validate_edit_effect
from app.planning_continuation import PreviewNeedsInput,candidate_adjustment_requested
from test_candidate_edit_effect import plan

def test_ambiguous_replace_and_remove_are_normal_clarifications():
 d=SimpleNamespace(plan=plan([['拙政园'],['留园','山塘街']]))
 for text in ['我想调整一下第二天，把第二天的一个景点换成更符合我偏好的园林，第一天的安排不要动。先给我看看修改后的版本，别保存。','我还是觉得第二天有点满。你帮我减少一站吧，尽量保留园林和吃东西的安排，第一天还是别动。']:
  assert candidate_adjustment_requested(text)
  assert '留园' in ambiguity_question(text,d) and '山塘街' in ambiguity_question(text,d)
 assert ambiguity_question('把第二天的山塘街换成艺圃，第一天别动。',d) is None
 assert ambiguity_question('你觉得会不会累？',d) is None

def test_optional_removal_is_not_one_less_scheduled_stop():
 old=plan([['拙政园'],['留园','山塘街']]);same=old.model_copy(deep=True)
 with pytest.raises(PreviewNeedsInput):validate_edit_effect(old,same,'第二天减少一站，第一天别动',{2})
 new=plan([['拙政园'],['留园']]);validate_edit_effect(old,new,'第二天减少一站，第一天别动',{2})
 with pytest.raises(PreviewNeedsInput):validate_edit_effect(old,same,'去掉第二天的山塘街，第一天别动',{2})

def test_candidate_budget_question_reads_evidence_not_places():
 assert evidence_question('现在这2000元预算真的够吗？住宿已经算进去了吗？少走路是不是已经核实过了？')
 assert not evidence_question('把预算改为3000元，重新规划')
 f=read_facts({'stops':[{'name':'留园','day_date':'2026-11-15','estimated_cost_fen':10000}], 'routes':[], 'constraints':{'total_budget_fen':200000}})
 assert f['operation_executed_this_turn'] is False and 'hotel quotation' in f['cost_scope']

def test_assistant_backup_does_not_acquire_scheduled_identity():
 import asyncio
 from uuid import uuid4
 from datetime import UTC,datetime,timedelta
 from app.place_content.contracts import Place
 from app.drafts.contracts import DraftItem
 from app.conversation_candidate.service import resolve_plan
 from test_candidate_input_authority import plan as input_plan
 identity=uuid4();now=datetime.now(UTC)
 park=Place(ref={'place_id':identity,'external_ref':{'provider_place_id':'fixture'}},name='人民公园',address='小南街8号',category='attraction',city='成都市',location={'longitude':104,'latitude':30},source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
 class Places:
  async def get_place(self,pid,**kwargs):
   assert pid==identity
   return park
  async def search(self,*args):raise AssertionError('backup must not query identity')
 p=input_plan({'item_ref':'park','name':'人民公园','duration_minutes':90,'duration_source':'planning_allocation'})
 p.days[0].items.append(DraftItem(item_ref='backup',kind='optional',name='备选院子',selection_origin='assistant_proposal',place_id=uuid4(),start_time='15:00',end_time='16:00',source_quote='只排人民公园'))
 history=[{'user':'人民公园，小南街8号','place_cards':[{'place':{'place_id':str(identity),'name':'人民公园','address':park.address,'city':'成都市'}}]}]
 result=asyncio.run(resolve_plan(p,'成都',SimpleNamespace(service=Places()),history,'只排人民公园',allow_suggestions=True))
 backup=result.days[0].items[1]
 assert backup.name=='备选院子' and backup.kind=='optional'
 assert backup.place_id is None and backup.start_time is None and backup.end_time is None


def test_repeated_save_boundary_is_not_a_new_travel_condition():
 from app.assistant_context import ContextEnvelope
 from app.conversation_candidate.binding import conditions_hash
 record={'status':'active','text':'先不要正式保存','key':'user_requirement','value':None,'scope':{'kind':'topic'},'strength':'soft'}
 one=ContextEnvelope(requirement_records=[record])
 two=one.model_copy(update={'requirement_records':[record,{**record,'source':{'ref':'another-message'}}]})
 assert conditions_hash(one)==conditions_hash(two)
 changed=one.model_copy(update={'requirement_records':[record,{**record,'text':'住宿必须有电梯'}]})
 assert conditions_hash(one)!=conditions_hash(changed)


def test_verification_does_not_reuse_historical_assistant_guesses():
 from app.companion_provider import ModelCompanionProvider
 from app.companion_contracts import CompanionContext
 from app.schemas import TravelGoalRouting
 goal=TravelGoalRouting(goal_type='travel_chat',confidence=1,target_runtime='companion',mutation_requested=False,trip_context_required=False,knowledge_required=False,live_fact_likely_required=False)
 context=CompanionContext(current_message='住宿核算了吗？',travel_goal=goal,read_tool_context={'candidate_read':{'verify_evidence_only':True}},recent_turns=[{'user':'预算含住宿','assistant':'假设酒店六七百'}])
 projected=ModelCompanionProvider._provider_context(context)
 assert projected['recent_turns']==[{'user':'预算含住宿'}]
 assert context.recent_turns[0]['assistant']=='假设酒店六七百'


def test_expired_and_legacy_candidate_evidence_cannot_look_save_ready():
 from datetime import datetime,UTC,timedelta
 from app.conversation_candidate.dialogue import candidate_status
 now=datetime.now(UTC)
 view={'stage':'ready','evidence_expires_at':(now+timedelta(minutes=5)).isoformat()}
 assert candidate_status(view,now)['stage']=='ready'
 assert candidate_status(view,now+timedelta(minutes=6))['stage']=='needs_review'
 assert view['stage']=='ready'
 assert candidate_status({'stage':'ready'},now)['stage']=='needs_review'
 assert candidate_status({'stage':'saved'},now)['stage']=='saved'
 assert candidate_adjustment_requested('请重新生成候选，行程不变，不保存。')
 assert not candidate_adjustment_requested('如果重新生成候选、行程不变，会怎样？')


def test_current_candidate_consultation_uses_shared_answer_without_formal_read_or_deletion(monkeypatch):
 import asyncio
 from unittest.mock import AsyncMock
 from app.assistant_capabilities import CapabilityDecision,answer_with_capabilities
 from app.assistant_context import ContextEnvelope
 from app.companion_contracts import CompanionDraft
 from app.conversation_candidate.dialogue import current_candidate_consultation
 envelope=ContextEnvelope()
 envelope._candidate_view={'stage':'ready','city':'苏州','draft_id':'current','draft_version':2,
  'start_date':'2026-11-14','end_date':'2026-11-15','stops':[],'routes':[], 'constraints':{'total_budget_fen':200000}}
 decision=CapabilityDecision(intent='itinerary',reason_code='saved_state',read_tasks=[
  {'source_quote':'安排累不累','capabilities':['itinerary'],'city':'苏州'},
  {'source_quote':'和轻松游有什么不同','capabilities':['itinerary'],'city':'苏州'}])
 assert current_candidate_consultation(decision,envelope)
 body='2000元是预算要求，住宿尚未核算，全天步行量未核实。'
 answer=AsyncMock(return_value=CompanionDraft(response_text=body))
 monkeypatch.setattr('app.shared_answer.generate_answer',answer)
 async def forbidden(*args,**kwargs):raise AssertionError('must not read a formal Trip')
 monkeypatch.setattr('app.assistant_capabilities._answer_leaf',forbidden)
 bundle,status=asyncio.run(answer_with_capabilities(None,decision,'安排累不累？和轻松游有什么不同？',[],envelope,None,None,None,'s','m',None))
 assert status=='complete' and bundle['assistant']==body
 answer.assert_awaited_once()
 context=answer.await_args.args[1]
 assert context.read_tool_context['candidate_read']['operation_executed_this_turn'] is False
 assert context.read_tool_context['candidate_read']['nights_between_trip_dates']==1
 assert not current_candidate_consultation(decision.model_copy(update={'capabilities':['web']}),envelope)
 assert not current_candidate_consultation(decision.model_copy(update={'city':'南京'}),envelope)
 from uuid import uuid4
 assert not current_candidate_consultation(decision,envelope.model_copy(update={'read_trip_id':uuid4()}))


def test_plain_candidate_provider_keeps_complete_budget_answer(monkeypatch):
 import asyncio,json
 from unittest.mock import AsyncMock
 from pydantic import SecretStr
 from app import companion_provider as provider
 from app.assistant_context import ContextEnvelope
 from app.shared_answer import candidate_context
 from app.companion_contracts import InformationNeed
 envelope=ContextEnvelope()
 envelope._candidate_view={'stage':'ready','stops':[],'routes':[],'constraints':{'total_budget_fen':200000}}
 context=candidate_context('2000元含住宿够吗？少走路核实了吗？',[],envelope)
 parts={'budget':'2000元是你要求的总预算，不能保证够。','lodging':'住宿尚未核算。','walking':'全天步行也未核实。'}
 body='\n\n'.join(parts.values())
 client=SimpleNamespace(close=AsyncMock())
 call=AsyncMock(return_value=SimpleNamespace(status='completed',output_text=json.dumps(parts)))
 monkeypatch.setattr(provider,'get_settings',lambda:SimpleNamespace(planner_api_key=SecretStr('fixture'),planner_model='fixture'))
 monkeypatch.setattr(provider,'build_model_client',lambda settings:client)
 monkeypatch.setattr(provider,'create_model_response',call)
 answer=asyncio.run(provider.ModelCompanionProvider().generate(context,InformationNeed(general_knowledge_allowed=True)))
 assert answer.response_text==body
 call.assert_awaited_once()
 assert call.await_args.kwargs['text_format']['name']=='candidate_evidence_answer'
