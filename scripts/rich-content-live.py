"""One first-attempt request per acceptance scenario; no selection of successes."""
import json,time,uuid,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/rich-content-20261031'
BASE='http://127.0.0.1:17400'
def call(path,payload=None):
    req=urllib.request.Request(BASE+path,data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None,
        headers={'Content-Type':'application/json','x-roamsync-access':'rich-content-local-acceptance'})
    with urllib.request.urlopen(req,timeout=140) as r:return json.load(r)
def session():return call('/api/v1/assistant/sessions',{'new_session':True})
def ask(name,s,message,city):
    context=s['messages'][-1].get('context',{}) if s['messages'] else {'version':'assistant-context-v1','topic_id':str(uuid.uuid4()),'browsing_city':city}
    if s.get('candidate'):
        context={**context,'displayed_candidate':{k:s['candidate'][k] for k in ('draft_id','draft_version','prepared_id','prepared_hash','presentation_hash')}}
    start=time.monotonic()
    result=call(f'/api/v1/assistant/sessions/{s["id"]}/messages',{'message':message,'message_id':str(uuid.uuid4()),'context':context})
    (OUT/(name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    last=result['messages'][-1];p=last.get('presentation',{})
    summary={'name':name,'session_id':result['id'],'seconds':round(time.monotonic()-start,2),'answer':last.get('assistant'),
        'subjects':(last.get('companion_result') or {}).get('visual_subjects'), 'inserts':p.get('inserts'),
        'attempts':p.get('media_attempts'),'candidate_version':(result.get('candidate') or {}).get('draft_version')}
    with (OUT/'live-summary.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(summary,ensure_ascii=False)+'\n')
    print(json.dumps(summary,ensure_ascii=True),flush=True)
    return result
if __name__=='__main__':
    s=ask('destination-first',session(),'苏州拙政园有什么值得体验的园林景观？我想先了解它的样子和游览感受。','苏州')
    ask('food-first',session(),'成都的牛油火锅和串串香有什么区别？有什么值得尝试的？','成都')
    ask('feelings-first',session(),'我最近有点犹豫要不要去苏州，不太想赶路。','苏州')
    ask('map-first',session(),'拙政园、平江路和苏州博物馆的位置分布是怎样的？想看位置关系，暂时不查具体交通路线。','苏州')
    s=ask('planner-first',s,'请生成苏州一日游候选，2026年11月14日，9点到17点，拙政园和苏州博物馆，预算每人500元，公交，安排午餐和休息。先给我看候选，不要正式保存。','苏州')
    if s.get('candidate'):
        ask('candidate-consult-first',s,'这份候选里的拙政园主要有什么园林景观值得慢慢看？','苏州')
