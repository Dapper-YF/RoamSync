import asyncio
from uuid import uuid4
from sqlalchemy import select,func
from app.database import AssistantSession,Trip
from app.assistant_context import ContextEnvelope
from app.conversation_candidate.binding import conditions_hash
from app.conversation_candidate.service import refresh_candidate,decide_candidate
from app.assistant_routes import CandidateRefreshInput,CandidateDecisionInput
from test_draft_promotion import stack,atomic_preview

def test_refresh_requires_exact_display_and_keeps_plan_then_adopts_original_words(stack):
 async def scenario():
  service,repo,places,owner,_,sessions,_=stack
  plan,view,sid,request=await atomic_preview(stack)
  async with sessions() as db,db.begin():
   row=await db.get(AssistantSession,sid)
   row.applied_actions={"conversation-owner":owner}
   row.messages=[{"id":str(uuid4()),"user":"先看看","assistant":"候选请核对","context":ContextEnvelope(topic_id="atomic-test").model_dump(mode="json")}]
  payload=CandidateRefreshInput(request_id=uuid4(),**{k:view[k] for k in ("prepared_id","prepared_hash","presentation_hash")})
  before=repo.get(owner,plan.draft_id)
  async with sessions() as db:
   count=await db.scalar(select(func.count()).select_from(Trip))
   result=await refresh_candidate(db,service,owner,sid,payload)
   refreshed=result.pending_action["presentation"]
   assert refreshed["draft_version"]==before.version+1
   assert refreshed["stage"]=="ready"
   assert await db.scalar(select(func.count()).select_from(Trip))==count
  assert repo.get(owner,plan.draft_id).plan==before.plan
  result=await decide_candidate(service,owner,sid,CandidateDecisionInput(protocol_version=2,request_id=uuid4(),accept=True,**{k:refreshed[k] for k in ("prepared_id","prepared_hash","presentation_hash")}),user_message="就按这份行程定了")
  assert result.trip_id
  assert result.messages[-1]["user"]=="就按这份行程定了"
 asyncio.run(scenario())
