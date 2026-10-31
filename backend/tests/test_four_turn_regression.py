from datetime import date
from app.assistant_memory import apply_memory, literal_conditions, MemoryUpdate, explicit_date_range
from app.assistant_context import ContextEnvelope
from app.companion_recommendations import recommendation_scope
from app.companion_contracts import CompanionContext
from app.travel_goal_router import route_travel_goal

PREFERENCE='我挺喜欢园林和当地小吃的，但不想走太多路，希望这趟玩得轻松一点，也不喜欢赶景点。'
CONDITIONS='我准备11月14日到15日去，两个人，从上海出发。整趟预算2000元，包含住宿，往返车票另算。你先记住这些条件。'

def test_preference_never_enters_place_selection():
 c=CompanionContext(current_message=PREFERENCE,current_destination='苏州',travel_goal=route_travel_goal(PREFERENCE))
 assert recommendation_scope(c) is None
 c=c.model_copy(update={'current_message':'请推荐三个景点，少走路。'})
 assert recommendation_scope(c)['count']==3

def test_origin_and_dates_preserve_real_destination():
 env=ContextEnvelope(topic_id='t')
 env,_,_=apply_memory(env,[],'我想去苏州','a',[MemoryUpdate(field='city',value='苏州',source_quote='苏州')])
 updates=[*literal_conditions(CONDITIONS),MemoryUpdate(field='city',value='上海',source_quote='上海')]
 env,_,_=apply_memory(env,[],CONDITIONS,'b',updates,today=date(2026,10,31))
 slots=env.conversation_memory['slots']
 assert slots['city']['value']=='苏州'
 assert slots['duration_days']['value']==2
 assert slots['start_date']['value']=='2026-11-14'
 assert slots['budget']['amount_fen']==200000
 assert explicit_date_range('如果11月14日到15日去呢？') is None

def test_selection_failure_reports_no_candidate_publication():
 import asyncio
 from types import SimpleNamespace
 from unittest.mock import AsyncMock
 from uuid import uuid4
 from app.assistant_turn import semantic_turn
 row=SimpleNamespace(id=uuid4(),trip_id=None,latest_run_id=None,pending_action=None,messages=[],applied_actions={})
 db=SimpleNamespace(scalar=AsyncMock(return_value=row),commit=AsyncMock(),rollback=AsyncMock())
 async def invalid(*args):
  raise ValueError('invalid plan sequence')
 result,_,_=asyncio.run(semantic_turn(db,row.id,'请生成两天候选，暂时不要正式保存。',uuid4(),{'topic_id':'t'},
  SimpleNamespace(owner=None),SimpleNamespace(saved_intentions_enabled=False),invalid))
 m=result.messages[-1]
 assert m['task_outcome']['stage']=='selection'
 assert m['task_outcome']['write_result']=='not_applied'
 assert '尚未进入路线核验' in m['assistant']
 assert result.pending_action is None

def test_generation_uses_supplied_authorization_without_read_tail():
 from app.conversation_candidate.commands import CandidateCommand,bind_generation_source,validate_command
 from test_candidate_commands import plan
 text='那就按照我们刚才聊的条件，帮我安排这两天的行程吧。先生成一份可以修改的候选方案放到右边，我想看看具体怎么安排，暂时不要正式保存。'
 parent=text.split('，我想看看')[0]
 command=CandidateCommand(action='generate',source_quote=text.split('，暂时')[0],plan=plan().model_dump())
 bound=bind_generation_source(command,parent,text)
 assert bound.source_quote in parent
 validate_command(bound,text)
 # Neither an unrelated span nor a hypothetical/negative parent grants authority.
 assert bind_generation_source(command,'如果帮我安排',text).source_quote in command.source_quote
