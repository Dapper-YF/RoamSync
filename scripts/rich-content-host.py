"""Isolated live acceptance host; never connects to formal travel data."""
import asyncio,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
for item in json.loads(subprocess.check_output(['docker','inspect','roamsync-api']))[0]['Config']['Env']:
    key,value=item.split('=',1)
    if key not in {'PATH','HOME','PWD','PYTHON_VERSION','PYTHON_SHA256','VIRTUAL_ENV'}:
        os.environ[key]=value.replace('host.docker.internal','127.0.0.1') if 'proxy' in key.lower() else value
os.environ.update(APP_ENV='test',DATABASE_URL='postgresql+psycopg://test:rich_test_only@127.0.0.1:15438/roamsync_rich_live_test',
    LANGGRAPH_DATABASE_URL='postgresql://test:rich_test_only@127.0.0.1:15438/roamsync_rich_live_test',
    ROAMSYNC_LOCAL_PRODUCT='1',ROAMSYNC_INTEGRATION_OWNER='rich-content-acceptance',
    ROAMSYNC_INTEGRATION_TOKEN='rich-content-local-acceptance',
    ROAMSYNC_LOCAL_ORIGINS='http://127.0.0.1:17400,http://127.0.0.1:17401',ALLOW_MAP_ESTIMATES='false')
asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from app.database import Base,engine
from app.place_content.repository import metadata as cm
from app.drafts.repository import metadata as dm
from app.draft_promotion.repository import metadata as pm
from app.travel_preferences.service import metadata as prefm
async def init():
    async with engine.begin() as con:
        for metadata in (Base.metadata,cm,dm,pm,prefm):await con.run_sync(metadata.create_all)
    await engine.dispose()
asyncio.run(init())
from app.main import app
import app.companion_provider as provider
import app.assistant_capabilities as selector
OUT=ROOT/'artifacts/rich-content-20261031'
OUT.mkdir(exist_ok=True)
raw=json.loads((OUT/'live-model-records.json').read_text(encoding='utf-8')) if (OUT/'live-model-records.json').exists() else []
def observe(original,stage):
    async def call(*args,**kwargs):
        result=await original(*args,**kwargs)
        raw.append({'stage':stage,'format':kwargs.get('text_format',{}).get('name'),'raw':result.output_text})
        (OUT/'live-model-records.json').write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding='utf-8')
        return result
    return call
provider.create_model_response=observe(provider.create_model_response,'answer')
selector.create_model_response=observe(selector.create_model_response,'selection')
import uvicorn
import selectors
server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=17400,log_level='warning'))
asyncio.run(server.serve(),loop_factory=lambda:asyncio.SelectorEventLoop(selectors.SelectSelector()))
