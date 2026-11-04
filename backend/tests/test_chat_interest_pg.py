import asyncio
from sqlalchemy import select
from test_draft_promotion import stack
from app.travel_preferences.chat import capture_chat_interests
from app.travel_preferences.service import preferences
from app.travel_preferences.contracts import TravelPreferences

def test_chat_learning_merges_and_manual_removal_is_not_replayed(stack):
 async def scenario():
  service,repo,places,owner,_,sessions,_=stack
  async with sessions() as db:
   await capture_chat_interests(db,owner,"我喜欢摄影和音乐")
   await db.commit()
   assert (await db.scalar(select(preferences.c.payload).where(preferences.c.owner_id==owner)))["interests"]==["摄影","音乐"]
   manual=TravelPreferences(interests=["音乐"],preferred_categories=["food"]).model_dump(mode="json")
   await db.execute(preferences.update().where(preferences.c.owner_id==owner).values(payload=manual));await db.commit()
   await capture_chat_interests(db,owner,"这次去成都")
   await capture_chat_interests(db,owner,"我喜欢建筑")
   await db.commit()
   saved=await db.scalar(select(preferences.c.payload).where(preferences.c.owner_id==owner))
   assert saved["interests"]==["音乐","建筑"]
   assert saved["preferred_categories"]==["food"]
   assert await db.scalar(select(preferences.c.payload).where(preferences.c.owner_id==owner+"-other")) is None
 asyncio.run(scenario())
