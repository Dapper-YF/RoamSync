"""Isolated live host/fixture for the Thinking acceptance. No production writes.

python scripts/thinking-stream-acceptance.py seed|host|web|verify
Provider credentials are inherited in memory, never written to evidence.
"""
import asyncio
from copy import deepcopy
import json
import logging
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/os.environ.get('ROAMSYNC_ACCEPTANCE_OUT','artifacts/thinking-stream-20261102')
sys.path.insert(0,str(ROOT/'backend'))

def configure():
    for item in json.loads(subprocess.check_output(['docker','inspect','roamsync-api']))[0]['Config']['Env']:
        key,value=item.split('=',1)
        if key not in {'PATH','HOME','PWD','PYTHON_VERSION','PYTHON_SHA256','VIRTUAL_ENV'}:
            os.environ[key]=value.replace('host.docker.internal','127.0.0.1') if 'proxy' in key.lower() else value
    os.environ.update(APP_ENV='test',DATABASE_URL='postgresql+psycopg://test:test@127.0.0.1:15437/roamsync_s6_thinking_live_test',
        LANGGRAPH_DATABASE_URL='postgresql://test:test@127.0.0.1:15437/roamsync_s6_thinking_live_test',
        ROAMSYNC_LOCAL_PRODUCT='1',ROAMSYNC_INTEGRATION_OWNER='thinking-acceptance',
        ROAMSYNC_INTEGRATION_TOKEN='thinking-isolated-only',
        ROAMSYNC_LOCAL_ORIGINS='http://127.0.0.1:17411',ALLOW_MAP_ESTIMATES='false')
    if os.name=='nt': asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

async def seed():
    from uuid import uuid4
    from sqlalchemy.dialects.postgresql import insert
    from app.database import Base,engine,AssistantSession,session_factory
    from app.place_content.repository import metadata as cm,places
    from app.drafts.repository import metadata as dm,drafts
    from app.draft_promotion.repository import metadata as pm,prepared_plans
    from app.travel_preferences.service import metadata as prefm
    from app.assistant_context import ContextEnvelope
    from app.conversation_candidate.binding import conditions_hash
    async with engine.begin() as connection:
        for metadata in (Base.metadata,cm,dm,pm,prefm):await connection.run_sync(metadata.create_all)
    source=json.loads((ROOT/'artifacts/candidate-consistency-20261031/target.json').read_text(encoding='utf8'))
    data=json.loads((ROOT/'artifacts/candidate-consistency-20261031/db.json').read_text(encoding='utf8'))
    action=deepcopy(source['pending_action']);action['owner_id']='thinking-acceptance'
    action['conditions_hash']=conditions_hash(ContextEnvelope.model_validate(source['messages'][-1]['context']))
    d=data['v2_travel_drafts'][0];p=max(data['v2_draft_prepared_plans'],key=lambda p:p['draft_version'])
    async with session_factory() as db:
        await db.execute(insert(drafts).values(id=d['id'],owner_id=action['owner_id'],version=d['version'],snapshot=d).on_conflict_do_nothing())
        await db.execute(insert(prepared_plans).values(id=p['id'],owner_id=action['owner_id'],snapshot=p).on_conflict_do_nothing())
        for activity in p['activities']:
            place=activity['place'];ref=place['ref']['external_ref']
            await db.execute(insert(places).values(place_id=place['ref']['place_id'],provider=ref.get('provider','amap'),
                namespace=ref.get('namespace','poi'),provider_place_id=ref['provider_place_id'],snapshot=place).on_conflict_do_nothing())
        row=AssistantSession(id=uuid4(),messages=source['messages'],pending_action=action,
            applied_actions={'conversation-owner':action['owner_id'],'conversation-topic':action['topic_id']})
        db.add(row);await db.commit()
        (OUT/'seed.json').write_text(json.dumps({'session_id':str(row.id),'topic_id':action['topic_id']},ensure_ascii=False),encoding='utf8')
    await engine.dispose()
    print('Isolated historical candidate seeded')

def web():
    from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
    import http.client
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT/'web/dist'),**kwargs)
        def do_GET(self):
            if self.path.startswith('/api/'):return self.proxy()
            if not (ROOT/'web/dist'/self.path.lstrip('/').split('?')[0]).is_file():self.path='/index.html'
            return super().do_GET()
        def do_POST(self):return self.proxy()
        def proxy(self):
            headers={k:v for k,v in self.headers.items() if k.lower() not in {'host','connection','origin'}}
            headers['x-roamsync-access']='thinking-isolated-only'
            conn=http.client.HTTPConnection('127.0.0.1',17410,timeout=150)
            try:
                conn.request(self.command,self.path,body=self.rfile.read(int(self.headers.get('Content-Length',0))) or None,headers=headers)
                response=conn.getresponse();self.send_response(response.status)
                for k,v in response.getheaders():
                    if k.lower() not in {'transfer-encoding','content-length','connection'}:self.send_header(k,v)
                self.send_header('Connection','close');self.end_headers()
                while data:=response.read1(65536):self.wfile.write(data);self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):pass
            finally:conn.close();self.close_connection=True
        def log_message(self,*args):pass
    ThreadingHTTPServer(('127.0.0.1',17411),Handler).serve_forever()


async def verify():
    from uuid import UUID
    from sqlalchemy import text
    from app.database import AssistantSession, session_factory, engine
    results=[]
    async with session_factory() as db:
        for path in OUT.glob('*-private.json'):
            snapshot=json.loads(path.read_text(encoding='utf8'))
            if not isinstance(snapshot,dict) or not snapshot.get('messages'):continue
            row=await db.get(AssistantSession,UUID(snapshot['id']))
            expected=snapshot['messages'][-1]
            actual=next(m for m in row.messages if m['id']==expected['id'])
            presentation=actual.get('presentation')
            results.append({'case':path.stem,'db_body_equal':actual['assistant']==expected['assistant'],
                'db_message_equal':actual==expected,
                'text_blocks_equal':actual['assistant']=='\n\n'.join(b['markdown'] for b in presentation['text_blocks']) if presentation else None,
                'dialogue_status':actual.get('dialogue_status')})
        trips=await db.scalar(text('SELECT count(*) FROM trips'))
    await engine.dispose()
    report={'isolated_trips':trips,'messages':results}
    (OUT/'sql-consistency.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report))
    if trips or not all(r['db_message_equal'] and r['text_blocks_equal'] is not False for r in results):
        raise RuntimeError('SQL consistency gate failed')

if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='web':web()
    else:
        configure()
        if sys.argv[1]=='seed':asyncio.run(seed())
        elif sys.argv[1]=='verify':asyncio.run(verify())
        elif sys.argv[1]=='host':
            logging.basicConfig(level=logging.INFO,format='%(message)s',handlers=[logging.FileHandler(OUT/'host.log',encoding='utf8')])
            from app.main import app
            import uvicorn,selectors
            server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=17410,log_level='warning'))
            asyncio.run(server.serve(),loop_factory=lambda:asyncio.SelectorEventLoop(selectors.SelectSelector()))
        else:raise ValueError('Unknown acceptance command')
