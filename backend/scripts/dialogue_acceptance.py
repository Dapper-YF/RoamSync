"""Full send_message, isolated PostgreSQL, actual GLM/AMap/web adapters.

before/after use identical fixed user sequences, independent fresh sessions.
Run from backend: python -B -m scripts.dialogue_acceptance before|after
No production DB, discarded failures, synthetic prefilled answers or retries.
"""
import asyncio
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/dialogue-repair-20261117'
CASES = {
 '日常交流': [
  '最近有点累，想出去换个环境，但又不想折腾，还没决定要不要出门。',
  '不是不想出门，只是不想打卡。我更想喝喝茶发发呆。',
  '我在南京，最好不跑远。先聊聊怎么选，不用找具体店，也不用排行程。',
  '今天先在家休息，先不聊去哪里了。'],
 '景点推荐': [
  '苏州推荐两个园林，我喜欢植物和水景，想慢慢逛，先不用排行程。',
  '只留一个吧，我不想连续逛两个相似的地方。你会选哪个？',
  '解释一下为什么它更适合我，不要因为我说慢慢逛就保证人少。',
  '如果我其实更喜欢石头和建筑，刚才的选择还成立吗？'],
 '美食推荐': [
  '成都春熙路附近，两个人吃饭，人均100以内，不吃辣。请帮我找两家合适的店，不一定吃火锅。',
  '便宜不代表适合我。你能确认它们的菜品不辣吗？不能的话直说，别靠评分判断。',
  '那先放下火锅和串串，换家常菜方向。保留我前面说的预算和口味。',
  '先别继续报新店名。你这次依据什么筛选，哪些还只是未知？'],
}


def configure(phase):
 from app.config import Settings,get_settings
 source=Settings(_env_file=ROOT/'.env')
 for name in ('planner_provider','planner_api_key','planner_model','planner_base_url','planner_proxy_url',
              'amap_rest_key','tavily_api_key','roamsync_tavily_api_key','tavily_base_url','tavily_proxy_url'):
  value=getattr(source,name)
  value=value.get_secret_value() if hasattr(value,'get_secret_value') else str(value)
  os.environ[name.upper()]=value.replace('host.docker.internal','127.0.0.1')
 os.environ.update(APP_ENV='test',DATABASE_URL='postgresql+psycopg://dialogue_test:dialogue_test_password@127.0.0.1:15451/roamsync_dialogue_test',
  LANGGRAPH_DATABASE_URL='postgresql://dialogue_test:dialogue_test_password@127.0.0.1:15451/roamsync_dialogue_test',
  ASSISTANT_DIALOGUE_V2='true' if phase=='after' else 'false',PLANNER_MAX_RETRIES='0',ALLOW_MAP_ESTIMATES='false')
 get_settings.cache_clear()
 return get_settings()


async def main():
 phase=sys.argv[1]
 if phase not in {'before','after'}:raise ValueError('phase')
 settings=configure(phase)
 suffix='-'+sys.argv[2] if len(sys.argv)>2 and sys.argv[2] in {'final','verified','accepted','delivery'} else ''
 target=OUT/(phase+suffix+'.json')
 if target.exists():raise RuntimeError('Evidence exists; keep failed runs instead of overwriting')
 from sqlalchemy import create_engine,select,func
 from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
 from sqlalchemy.pool import NullPool
 from app.database import AssistantSession,Trip,Activity,PlanningRun,PlanRevision
 from app.assistant_service import send_message
 from app.assistant_places import ContentServicePlaces
 from app.place_content.provider import AMapContentProvider
 from app.place_content.repository import ContentRepository
 from app.place_content.service import PlaceContentService
 engine=create_async_engine(settings.database_url,poolclass=NullPool)
 sessions=async_sessionmaker(engine,expire_on_commit=False)
 sync_engine=create_engine(settings.database_url)
 port=ContentServicePlaces(PlaceContentService(AMapContentProvider(settings.amap_rest_key),ContentRepository(sync_engine)),
  owner='dialogue-quality-synthetic-'+phase)
 rows=[]
 async def counts():
  async with sessions() as db:
   return {model.__tablename__:await db.scalar(select(func.count()).select_from(model)) for model in (Trip,Activity,PlanningRun,PlanRevision)}
 before=await counts()
 def save(after=None):
  target.write_text(json.dumps({'phase':phase,'scope':'full send_message, actual providers, isolated PostgreSQL; no browser',
   'cases':CASES,'before_counts':before,'after_counts':after,'records':rows},ensure_ascii=False,indent=2,default=str),encoding='utf-8')
 sem=asyncio.Semaphore(2)
 async def case(name,questions):
  async with sem:
   async with sessions() as db:
    row=AssistantSession(messages=[],applied_actions={});db.add(row);await db.commit();sid=row.id
   for i,question in enumerate(questions):
    start=time.monotonic();r={'scenario':name,'turn':i+1,'user':question,'session_id':str(sid)}
    try:
     from app.dialogue_service import dialogue_observer
     observed=[]
     capture=dialogue_observer.set(observed.append)
     async with sessions() as db:
      row=await asyncio.wait_for(send_message(db,sid,question,uuid4(),context={'topic_id':'quality-repair'},place_port=port),180)
      result=row.messages[-1]
      r.update(answer=result.get('assistant'),turn_record=result)
     r['answer_stages']=observed
     dialogue_observer.reset(capture)
     async with sessions() as db:
      restored=await db.get(AssistantSession,sid)
      r['reload_equal']=restored.messages[-1].get('assistant')==r['answer']
    except Exception as exc:
     from app.assistant_reliability import error_details
     r['error']=error_details(exc,'acceptance')
    r['seconds']=round(time.monotonic()-start,2);rows.append(r);save()
    print(json.dumps({'scenario':name,'turn':i+1,'seconds':r['seconds'],'error':r.get('error',{}).get('category'),
      'dialogue':r.get('turn_record',{}).get('read_tools',{}).get('dialogue')},ensure_ascii=False),flush=True)
 try:
  await asyncio.gather(*(case(*entry) for entry in CASES.items()))
  save(await counts())
 finally:
  await engine.dispose();sync_engine.dispose()

if __name__=='__main__':
 sys.stdout.reconfigure(encoding='utf-8')
 if sys.platform=='win32':asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
 asyncio.run(main())
