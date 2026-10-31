"""Actual isolated SQL/API acceptance using a previously valid candidate seed."""
import asyncio,json,os,sys,uuid,runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
OUT=ROOT/'artifacts/rich-content-release-20261031'
os.environ.update(APP_ENV='test',DATABASE_URL='postgresql+psycopg://test:rich_test_only@127.0.0.1:15438/roamsync_rich_live_test',
LANGGRAPH_DATABASE_URL='postgresql://test:rich_test_only@127.0.0.1:15438/roamsync_rich_live_test')
asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from sqlalchemy.dialects.postgresql import insert
from app.database import AssistantSession,session_factory,engine
from app.drafts.repository import drafts
from app.draft_promotion.repository import prepared_plans
from app.place_content.repository import places
from app.assistant_context import ContextEnvelope
from app.conversation_candidate.binding import conditions_hash
source=json.loads((ROOT/'artifacts/candidate-consistency-20261031/target.json').read_text(encoding='utf-8'))
data=json.loads((ROOT/'artifacts/candidate-consistency-20261031/db.json').read_text(encoding='utf-8'))
async def seed():
    action=source['pending_action'];action['owner_id']='rich-content-acceptance'
    action['conditions_hash']=conditions_hash(ContextEnvelope.model_validate(source['messages'][-1]['context']))
    d=data['v2_travel_drafts'][0];p=max(data['v2_draft_prepared_plans'],key=lambda p:p['draft_version'])
    async with session_factory() as db:
        await db.execute(insert(drafts).values(id=d['id'],owner_id=action['owner_id'],version=d['version'],snapshot=d).on_conflict_do_nothing())
        await db.execute(insert(prepared_plans).values(id=p['id'],owner_id=action['owner_id'],snapshot=p).on_conflict_do_nothing())
        for activity in p['activities']:
            place=activity['place'];ref=place['ref']['external_ref']
            await db.execute(insert(places).values(place_id=place['ref']['place_id'],provider=ref.get('provider','amap'),namespace=ref.get('namespace','poi'),provider_place_id=ref['provider_place_id'],snapshot=place).on_conflict_do_nothing())
        row=AssistantSession(id=uuid.uuid4(),messages=source['messages'],pending_action=action,
            applied_actions={'conversation-owner':action['owner_id'],'conversation-topic':action['topic_id']})
        db.add(row);await db.commit();sid=str(row.id)
    await engine.dispose();return sid
sid=asyncio.run(seed())
live=runpy.run_path(str(ROOT/'scripts/rich-content-live.py'))
live['ask'].__globals__['OUT']=OUT
call,ask=live['call'],live['ask']
session=call('/api/v1/assistant/sessions/'+sid)
(OUT/'seed.json').write_text(json.dumps(session,ensure_ascii=False,indent=2),encoding='utf-8')
session=ask('candidate-consult',session,'这份候选里的拙政园有哪些园林景观值得慢慢看？如果有对应参考照片可以配一张。','苏州')
session=ask('candidate-publish',session,'请把第二天的留园换成艺圃，第一天的安排不要动。先给我看看修改后的版本，别保存。','苏州')
fresh=live['session']()
ask('mood',fresh,'我最近有点犹豫要不要去苏州，不太想赶路。','苏州')
for name,old in [('destination','destination-recheck'),('map','map-recheck'),('food','food-first')]:
    recorded=json.loads((ROOT/f'artifacts/rich-content-20261031/{old}.json').read_text(encoding='utf-8'))
    actual=call('/api/v1/assistant/sessions/'+recorded['id'])
    assert actual['messages']==recorded['messages']
    (OUT/(name+'.json')).write_text(json.dumps(actual,ensure_ascii=False,indent=2),encoding='utf-8')
