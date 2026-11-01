"""Bounded issue-A evidence on a restored, isolated PostgreSQL database only.

No formal SQL writes. Private model/turn records remain in ignored artifacts.
"""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('MEDIA_A_EVIDENCE_DIR',str(ROOT/'artifacts/media-intent-a-20261101')))
DB_NAME=os.environ.get('MEDIA_A_DATABASE','roamsync_rich_live_test')
if not DB_NAME.startswith('roamsync_') or not DB_NAME.endswith('_test'):raise ValueError('isolated test DB required')
OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'backend'))


def configure():
    for value in json.loads(subprocess.check_output(['docker','inspect','roamsync-api']))[0]['Config']['Env']:
        key,value=value.split('=',1)
        if key not in {'PATH','HOME','PWD','PYTHON_VERSION','PYTHON_SHA256','VIRTUAL_ENV'}:
            os.environ[key]=value.replace('host.docker.internal','127.0.0.1') if 'proxy' in key.lower() else value
    os.environ.update(APP_ENV='test',DATABASE_URL=f'postgresql+psycopg://test:rich_test_only@127.0.0.1:15438/{DB_NAME}',
        LANGGRAPH_DATABASE_URL=f'postgresql://test:rich_test_only@127.0.0.1:15438/{DB_NAME}',
        ROAMSYNC_LOCAL_PRODUCT='1',ROAMSYNC_INTEGRATION_OWNER='rich-content-acceptance',
        ROAMSYNC_INTEGRATION_TOKEN='rich-content-local-acceptance',
        ROAMSYNC_LOCAL_ORIGINS='http://127.0.0.1:17400,http://127.0.0.1:17401',ALLOW_MAP_ESTIMATES='false')
    if os.name=='nt': asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def save(name,value):
    (OUT/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str),encoding='utf-8')


def host():
    import app.companion_provider as provider
    import app.assistant_capabilities as selector
    record_file=OUT/'live-model-records-private.json'
    records=json.loads(record_file.read_text(encoding='utf-8')) if record_file.exists() else []
    def observe(original,stage):
        async def call(*args,**kwargs):
            result=await original(*args,**kwargs)
            records.append({'stage':stage,'format':kwargs.get('text_format'),
                'raw':result.output_text,'level':'real model, private local evidence'})
            save('live-model-records-private',records)
            return result
        return call
    provider.create_model_response=observe(provider.create_model_response,'answer')
    selector.create_model_response=observe(selector.create_model_response,'selection')
    from app.main import app
    import uvicorn,selectors
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=17400,log_level='info'))
    asyncio.run(server.serve(),loop_factory=lambda:asyncio.SelectorEventLoop(selectors.SelectSelector()))


async def replay():
    from unittest.mock import AsyncMock
    from app.answer_presentation import prepare,canonical_text
    source=json.loads((OUT/'formal-source-private.json').read_text(encoding='utf-8'))
    prior=json.loads((ROOT/'artifacts/rich-content-release-20261031/production-chat.json').read_text(encoding='utf-8'))
    photo=next(r for r in prior['messages'][-1]['presentation']['resources'].values() if r.get('topic')=='远香堂')
    report=[]
    for mid,subject,city in [('d5dfeac3-1484-4bcb-9fea-5532d6ce2f43','远香堂','苏州'),('0dfea2da-73fc-4cf9-83b7-ffdfdecc6360','泉州开元寺','泉州')]:
        original=next(m for m in source['messages'] if m['id']==mid)
        no_search=AsyncMock(side_effect=AssertionError('original has no image intent'))
        before=await prepare(original,discover=no_search);no_search.assert_not_called()
        supplied=deepcopy(original);supplied['visual_subjects']=[{'subject':subject,'kind':'architecture','city':city}]
        supplied.pop('presentation',None)
        search=AsyncMock(return_value=photo if subject=='远香堂' else None)
        after=await prepare(supplied,discover=search)
        assert '\n\n'.join(b['markdown'] for b in after['text_blocks'])==canonical_text(original)
        assert search.call_args.args[1]==city
        if subject=='远香堂': assert after['inserts']==[{'after':'b1','type':'image','ref':'image-0'}]
        report.append({'message_id':mid,'level':'deterministic historical prose replay with supplied media hint; not live model evidence',
            'before':before,'after':after,'query':search.call_args.args})
    save('historical-replay',report)
    print('Historical replay passed: body unchanged, original no search, recovered intent scopes Suzhou/Quanzhou; Yuanxiang b1')


async def seed():
    from sqlalchemy import update,select
    from sqlalchemy.dialects.postgresql import insert
    from app.database import AssistantSession,session_factory,engine
    from app.drafts.repository import drafts
    from app.draft_promotion.repository import prepared_plans
    from app.assistant_context import ContextEnvelope
    from app.conversation_candidate.binding import conditions_hash
    source=json.loads((OUT/'formal-source-private.json').read_text(encoding='utf-8'))
    target='d5dfeac3-1484-4bcb-9fea-5532d6ce2f43'
    index=next(i for i,m in enumerate(source['messages']) if m['id']==target)
    action=deepcopy(source['pending_action']);action['owner_id']='rich-content-acceptance'
    # Clone the real active candidate and binding, never the formal session.
    env=ContextEnvelope.model_validate(source['messages'][index]['context'])
    action['conditions_hash']=conditions_hash(env)
    async with session_factory() as db:
        for table,ident in [(drafts,action['presentation']['draft_id']),(prepared_plans,action['presentation']['prepared_id'])]:
            row=(await db.execute(select(table).where(table.c.id==ident))).mappings().one()
            snapshot=deepcopy(row['snapshot']);snapshot.pop('owner_id',None)
            await db.execute(update(table).where(table.c.id==ident).values(owner_id=action['owner_id'],snapshot=snapshot))
        seeds={}
        for name in ['yuanxiang','quanzhou-candidate','yipu']:
            sid=uuid.uuid4()
            db.add(AssistantSession(id=sid,messages=deepcopy(source['messages'][:index]),pending_action=deepcopy(action),
                applied_actions={'conversation-owner':action['owner_id'],'conversation-topic':action['topic_id']}))
            seeds[name]=str(sid)
        await db.commit()
    await engine.dispose();save('seeds',seeds);print('Cloned real source context into two isolated sessions')


def live(case):
    import runpy
    original=runpy.run_path(str(ROOT/'scripts/rich-content-live.py'))
    original['ask'].__globals__['OUT']=OUT
    ask,call,new=original['ask'],original['call'],original['session']
    seeds=json.loads((OUT/'seeds.json').read_text())
    cases={
        'yipu':('艺圃的照片有吗，给我看看。','苏州'),
        'yuanxiang':('苏州拙政园有什么值得看的地方？尤其是远香堂，我想了解一下它的建筑和景色。','苏州'),
        'quanzhou-candidate':('泉州开元寺的东西塔有什么特别之处？','苏州'),
        'quanzhou-fresh':('泉州开元寺的东西塔有什么特别之处？','泉州'),
        'mood':('我最近有点累，想找个地方散散心，但不想赶景点。',''),
        'completed':('请把第二天的留园换成艺圃，第一天的安排不要动。先给我看看修改后的版本，别保存。','苏州')}
    if case=='completed':
        # Existing approved valid v2 seed, independently of the original stale v3.
        script=(ROOT/'scripts/rich-content-release-acceptance.py').read_text(encoding='utf-8')
        prefix=script.split('sid=asyncio.run(seed())')[0].replace('/roamsync_rich_live_test',f'/{DB_NAME}')
        scope={'__file__':str(ROOT/'scripts/rich-content-release-acceptance.py')}
        exec(compile(prefix,'existing_valid_seed','exec'),scope)
        sid=asyncio.run(scope['seed']())
        async def reset_isolated_fixture():
            from sqlalchemy import update
            from app.database import session_factory,engine
            from app.drafts.repository import drafts
            from app.draft_promotion.repository import prepared_plans
            # The restored DB has the later v3 of this same historical draft.
            # Reproduce the approved v2 fixture only in this isolated database.
            d=scope['data']['v2_travel_drafts'][0]
            p=max(scope['data']['v2_draft_prepared_plans'],key=lambda p:p['draft_version'])
            async with session_factory() as db:
                await db.execute(update(drafts).where(drafts.c.id==d['id']).values(owner_id='rich-content-acceptance',version=d['version'],snapshot=d))
                await db.execute(update(prepared_plans).where(prepared_plans.c.id==p['id']).values(owner_id='rich-content-acceptance',snapshot=p))
                await db.commit()
            await engine.dispose()
        asyncio.run(reset_isolated_fixture())
        s=call('/api/v1/assistant/sessions/'+sid)
        save('completed-before',s)
    else: s=call('/api/v1/assistant/sessions/'+seeds[case]) if case in seeds else new()
    message,city=cases[case]
    result=ask(case,s,message,city)
    m=result['messages'][-1]
    print('media result',json.dumps({'subjects':(m.get('companion_result') or {}).get('visual_subjects') or m.get('visual_subjects'),
        'intent':m.get('presentation',{}).get('media_intent'),'attempts':m.get('presentation',{}).get('media_attempts'),
        'events':[(e['stage'],e['status']) for e in m.get('execution_summary',{}).get('events',[]) if e['stage'] in {'media_intent','shared_answer','candidate_publish'}]},ensure_ascii=True))


async def fresh_answer():
    """Isolate the ordinary answer boundary from a recorded selector failure.

    One live answer call, real image discovery/persistence. This is explicitly
    NOT another all-live HTTP routing test, and does not replace its failure.
    """
    from app.companion_provider import ModelCompanionProvider
    from app.companion_contracts import CompanionContext,InformationNeed
    from app.travel_goal_router import route_travel_goal
    from app.shared_answer import generate_answer
    from app.assistant_context import ContextEnvelope
    from app.assistant_reliability import TurnDiagnostics,active_turn
    from app.answer_presentation import prepare
    from app.database import AssistantSession,session_factory,engine
    message='泉州开元寺的东西塔有什么特别之处？'
    env=ContextEnvelope(topic_id=str(uuid.uuid4()))
    context=CompanionContext(current_message=message,travel_goal=route_travel_goal(message))
    provider=ModelCompanionProvider(capture_visible_outputs=True)
    diagnostics=TurnDiagnostics('fresh-answer-boundary');token=active_turn.set(diagnostics)
    try: draft=await generate_answer(provider,context,InformationNeed(general_knowledge_allowed=True))
    finally: active_turn.reset(token)
    turn={'id':str(uuid.uuid4()),'user':message,'assistant':draft.response_text,'context':env.model_dump(mode='json'),
        'visual_subjects':[s.model_dump(mode='json') for s in draft.visual_subjects],'execution_summary':diagnostics.summary('complete')}
    turn['presentation']=await prepare(turn)
    async with session_factory() as db:
        row=AssistantSession(id=uuid.uuid4(),messages=[turn],applied_actions={'conversation-owner':'rich-content-acceptance','conversation-topic':env.topic_id})
        db.add(row);await db.commit();sid=str(row.id)
    await engine.dispose()
    import runpy
    call=runpy.run_path(str(ROOT/'scripts/rich-content-live.py'))['call']
    saved=call('/api/v1/assistant/sessions/'+sid)
    save('quanzhou-answer-boundary',saved)
    save('quanzhou-answer-boundary-model-private',{'level':fresh_answer.__doc__,'observations':provider.observations,'draft':draft.model_dump(mode='json')})
    print('Fresh answer boundary:',json.dumps({'subjects':turn['visual_subjects'],'attempts':turn['presentation']['media_attempts'],'inserts':turn['presentation']['inserts']},ensure_ascii=True))


async def delivery_replay():
    """Actual recorded no-hint answer; real Commons, SQL and final rendering.

    No model call and no injected photo/subject. Not an all-live answer claim.
    """
    from app.database import AssistantSession,session_factory,engine
    from app.answer_presentation import attach
    source=json.loads((OUT/'formal-source-private.json').read_text(encoding='utf-8'))
    original=next(m for m in source['messages'] if m['id']=='dceaf5df-2423-45e2-b09d-51b51adfc06b')
    turn=deepcopy(original);turn.pop('presentation',None)
    assert turn.get('visual_subjects')==[]
    async with session_factory() as db:
        row=AssistantSession(id=uuid.uuid4(),messages=[turn],applied_actions={
            'conversation-owner':'rich-content-acceptance','conversation-topic':turn['context']['topic_id']})
        db.add(row);await db.commit()
        row=await attach(db,row,turn['id']);sid=str(row.id)
        result=row.messages[-1]
    await engine.dispose()
    import runpy
    call=runpy.run_path(str(ROOT/'scripts/rich-content-live.py'))['call']
    save('yipu-no-hint-replay',call('/api/v1/assistant/sessions/'+sid))
    save('yipu-no-hint-level',{'level':delivery_replay.__doc__,'source_message':turn['id']})
    print(json.dumps({'delivery':result['presentation']['image_delivery'],'attempts':result['presentation']['media_attempts'],'inserts':result['presentation']['inserts']},ensure_ascii=True))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    configure()
    mode=sys.argv[1]
    if mode=='host': host()
    elif mode=='replay': asyncio.run(replay())
    elif mode=='seed': asyncio.run(seed())
    elif mode=='live': live(sys.argv[2])
    elif mode=='fresh-answer': asyncio.run(fresh_answer())
    elif mode=='delivery-replay': asyncio.run(delivery_replay())
