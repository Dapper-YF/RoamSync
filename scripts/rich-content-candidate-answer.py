"""Two live answer calls on an existing recorded valid candidate, no publish/SQL."""
import asyncio,json,os,sys,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
OUT=ROOT/'artifacts/rich-content-final-20261031'
values={}
for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
    if '=' in line and not line.lstrip().startswith('#'):
        k,v=line.split('=',1);values[k.strip()]=v.strip().strip('"').strip("'")
for k,v in values.items():
    if k.startswith(('PLANNER_','INTENT_','TAVILY_')):os.environ[k]=v.replace('host.docker.internal','127.0.0.1') if 'PROXY' in k else v
if values.get('CONTAINER_HTTPS_PROXY'):
    os.environ['HTTPS_PROXY']=values['CONTAINER_HTTPS_PROXY'].replace('host.docker.internal','127.0.0.1')
os.environ.update(APP_ENV='test',DATABASE_URL='postgresql+psycopg://test:test@127.0.0.1:15438/offline_answer_test',LANGGRAPH_DATABASE_URL='postgresql://test:test@127.0.0.1:15438/offline_answer_test')
from app.shared_answer import candidate_context,completed_context,generate_answer
from app.companion_provider import ModelCompanionProvider
from app.companion_contracts import InformationNeed
from app.assistant_context import ContextEnvelope
from app.answer_presentation import prepare
source=json.loads((ROOT/'artifacts/candidate-consistency-20261031/target.json').read_text(encoding='utf-8'))
view=source['pending_action']['presentation']
envelope=ContextEnvelope.model_validate(source['messages'][-1]['context']);envelope._candidate_view=view
message='这份候选里的拙政园有什么值得慢慢看的园林景观？'
async def run():
    contexts=[('candidate-consultation',candidate_context(message,source['messages'],envelope)),
        ('post-publication-answer',completed_context(message,source['messages'],{},view))]
    for name,context in contexts:
        draft=await generate_answer(ModelCompanionProvider(),context,InformationNeed(general_knowledge_allowed=True))
        turn={'id':str(uuid.uuid4()),'user':message,'assistant':draft.response_text,'context':envelope.model_dump(mode='json'),
            'visual_subjects':[s.model_dump(mode='json') for s in draft.visual_subjects]}
        turn['presentation']=await prepare(turn)
        record={'id':str(uuid.uuid4()),'trip_id':None,'latest_run_id':None,'pending_action':None,'messages':[turn],
            'conversation':{'topic_id':envelope.topic_id},'validation_level':'live shared answer on recorded valid candidate; no candidate publication, persistence or CAS exercised',
            'candidate_binding':{k:view[k] for k in ('draft_id','draft_version','prepared_id','presentation_hash')},'model_result':draft.model_dump(mode='json')}
        (OUT/(name+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        print(name,'subjects',turn['visual_subjects'],'inserts',turn['presentation']['inserts'],flush=True)
asyncio.run(run())
