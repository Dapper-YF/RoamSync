"""Live regression against the official source and the one disposable test DB.

Uses existing provider credentials without printing them. Never connects to the
official DB and never seeds production. Outputs only synthetic scenario data.
"""
import argparse
import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser()
    parser.add_argument("--scenario",choices=["outline","budget","creation","adoption"],required=True)
    args=parser.parse_args()
    keys={"AMAP_REST_KEY","PLANNER_API_KEY","PLANNER_MODEL","PLANNER_PROVIDER","PLANNER_BASE_URL","PLANNER_PROXY_URL",
          "TAVILY_API_KEY","ROAMSYNC_TAVILY_API_KEY","TAVILY_BASE_URL","TAVILY_PROXY_URL"}
    for line in (ROOT/".env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key,value=line.split("=",1)
            if key.strip() in keys:
                os.environ[key.strip()]=value.strip().strip('"\'')
    for key in ("PLANNER_PROXY_URL","TAVILY_PROXY_URL"):
        os.environ[key]=os.environ.get(key,"").replace("host.docker.internal","127.0.0.1")
    os.environ.update(APP_ENV="test",ROAMSYNC_LOCAL_PRODUCT="0",ROAMSYNC_ISOLATED_INTEGRATION="1",
        ROAMSYNC_INTEGRATION_OWNER="repair-acceptance",ROAMSYNC_INTEGRATION_TOKEN=uuid.uuid4().hex,
        DATABASE_URL="postgresql+psycopg://roamsync_test:roamsync_test_password@127.0.0.1:15435/roamsync_test",
        LANGGRAPH_DATABASE_URL="postgresql://roamsync_test:roamsync_test_password@127.0.0.1:15435/roamsync_test",
        ALLOW_MAP_ESTIMATES="false",ASSISTANT_SEMANTIC_TOOLS="true",SAVED_INTENTIONS_ENABLED="true")
    if os.name=="nt":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.path.insert(0,str(ROOT/"backend"))
    os.chdir(ROOT/"backend")
    from fastapi.testclient import TestClient
    from app.main import app
    messages={
        "outline":["下个月想去泉州玩三天，我喜欢老街和小吃，走路不想太累。先帮我想想怎么玩，不用保存。",
                   "我还没有选任何景点。请你主动推荐泉州适合我的地方，说明为什么值得去，再给我一个三天的大致安排。"],
        "budget":["泉州和景德镇哪个更适合一个人周末去？我从南昌出发，主要想逛老街、吃小吃，预算800元。请比较后给一个建议，暂时不用创建旅行。",
                  "800元包含从南昌往返的交通和两晚住宿。按这个预算和周末时间，你还推荐泉州吗？请把交通、住宿、吃饭分别估算，再给结论，不要只比较景点。"],
        "creation":["帮我规划成都三日游，喜欢老街和小吃，节奏轻松，预算1200元，先给候选不要保存。","明天开始"],
    }
    evidence=[]
    output=ROOT/"artifacts"/"product-repair"
    output.mkdir(parents=True,exist_ok=True)
    destination=output/(args.scenario+"-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".json")
    with TestClient(app,headers={"x-roamsync-access":os.environ["ROAMSYNC_INTEGRATION_TOKEN"]}) as client:
        if args.scenario=='adoption':
            previous=next((json.loads(path.read_text(encoding='utf-8'))[-1]['response']
                for path in sorted(output.glob('creation-*.json'),reverse=True)
                if (json.loads(path.read_text(encoding='utf-8'))[-1].get('response',{}).get('candidate') or {}).get('stage')=='ready'),None)
            if not previous:
                raise RuntimeError('No successful isolated creation to continue')
            response=client.get('/api/v1/assistant/sessions/'+previous['id'])
            current=response.json()
            topic=current['conversation']['topic_id']
            stop=current['candidate']['stops'][0]
            duration=max(30,stop['duration_minutes']-15)
            messages['adoption']=[f"请把{stop['name']}的停留时间改为{duration}分钟，其他安排保持不变，先预览不要保存。"]
        else:
            response=client.post("/api/v1/assistant/sessions",json={"new_session":True})
            topic="repair-"+str(uuid.uuid4())
        response.raise_for_status()
        sid=response.json()["id"]
        for text in messages[args.scenario]:
            response=client.post(f"/api/v1/assistant/sessions/{sid}/messages",json={"message":text,"message_id":str(uuid.uuid4()),
                "context":{"version":"assistant-context-v1","topic_id":topic,"prefer_flexible":True}})
            data=response.json()
            evidence.append({"message":text,"http_status":response.status_code,"response":data})
            destination.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding="utf-8")
            last=data.get("messages",[{}])[-1]
            candidate=data.get("candidate")
            print(json.dumps({"scenario":args.scenario,"http_status":response.status_code,"assistant":last.get("assistant"),
                "candidate_stage":candidate.get("stage") if candidate else None,"stops":len(candidate.get("stops",[])) if candidate else 0,
                "execution":last.get("execution_summary")},ensure_ascii=False),flush=True)
        if args.scenario=='adoption':
            view=data.get('candidate')
            assert view and view['stage']=='ready', 'Candidate modification did not produce a ready plan'
            assert view['stops'][0]['duration_minutes']==duration
            adopted=client.post(f'/api/v1/assistant/sessions/{sid}/candidate-decision',json={
                'protocol_version':2,'request_id':str(uuid.uuid4()),'prepared_id':view['prepared_id'],
                'prepared_hash':view['prepared_hash'],'presentation_hash':view['presentation_hash'],'accept':True})
            receipt=adopted.json()
            evidence.append({'operation':'adopt','http_status':adopted.status_code,'response':receipt})
            destination.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
            adopted.raise_for_status()
            trip=receipt['trip_id']
            actual=client.get(f'/api/v1/trips/{trip}').json()
            days=client.get(f'/api/v1/trips/{trip}/days').json()
            reread=client.get(f'/api/v1/assistant/sessions/{sid}').json()
            evidence.append({'operation':'refresh','trip':actual,'days':days,'session':reread})
            destination.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
            assert actual['activity_count']==len(view['stops']) and reread['trip_id']==trip
            print(json.dumps({'adopted':True,'saved_activities':actual['activity_count'],'saved_days':len(days)},ensure_ascii=False),flush=True)
    print("Evidence: "+str(destination),flush=True)


if __name__=="__main__":
    main()
