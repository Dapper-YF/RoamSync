"""Run the current release images against one disposable tmpfs database.

--start leaves the environment available for browser acceptance; --stop is the
required end of that acceptance. Startup failures clean up automatically. A
subsequent start recovers our expired lease after an interrupted acceptance.
No host source mount, production database access or provider credential output.
"""
import argparse
from datetime import datetime,UTC,timedelta
import json
from pathlib import Path
import subprocess
import time
import urllib.request
import uuid

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/product-repair/rehearsal'
NETWORK='roamsync-repair-rehearsal'
MARKER='release-rehearsal'
NAMES=['roamsync-rehearsal-web','roamsync-rehearsal-worker','roamsync-rehearsal-api','roamsync-rehearsal-postgres']


def docker(*args):
    return subprocess.check_output(['docker',*args],cwd=ROOT,stderr=subprocess.PIPE,text=True).strip()


def inspect(kind,name):
    try:return json.loads(docker(kind,'inspect',name))[0]
    except subprocess.CalledProcessError:return None


def stop():
    for name in NAMES:
        item=inspect('container',name)
        if item:
            if item['Config']['Labels'].get('roamsync.temporary')!=MARKER:
                raise RuntimeError('Refusing to remove an unmarked container: '+name)
            docker('rm','-f',name)
    network=inspect('network',NETWORK)
    if network:
        if network.get('Labels',{}).get('roamsync.temporary')!=MARKER:
            raise RuntimeError('Refusing to remove an unmarked network')
        docker('network','rm',NETWORK)
    if (OUT/'environment.json').exists():
        record=json.loads((OUT/'environment.json').read_text())
        record['resources_removed']=True
        (OUT/'environment.json').write_text(json.dumps(record,indent=2))
    print('Rehearsal containers and network removed; no persistent test volume.',flush=True)


def start(source_ref=None):
    if ROOT.resolve()!=Path('E:/Study/RoamSync').resolve():
        raise RuntimeError('Release rehearsal must use the official source')
    OUT.mkdir(parents=True,exist_ok=True)
    previous=OUT/'environment.json'
    if previous.exists():
        record=json.loads(previous.read_text())
        if not record.get('resources_removed') and datetime.fromisoformat(record['expires_at'])<datetime.now(UTC):
            stop()
    if docker('ps','-aq','--filter','label=roamsync.temporary'):
        raise RuntimeError('Another temporary environment is active; finish and clean it first')
    official=inspect('container','roamsync-api')
    if not official:raise RuntimeError('Official API settings unavailable')
    env=dict(value.split('=',1) for value in official['Config']['Env'])
    env.update(DATABASE_URL='postgresql+psycopg://roamsync_test:roamsync_test_password@postgres:5432/roamsync_test',
        LANGGRAPH_DATABASE_URL='postgresql://roamsync_test:roamsync_test_password@postgres:5432/roamsync_test',
        ROAMSYNC_INTEGRATION_OWNER='repair-acceptance',ROAMSYNC_INTEGRATION_TOKEN=uuid.uuid4().hex,
        ROAMSYNC_LOCAL_ORIGINS='http://127.0.0.1:17400,http://localhost:17400',ALLOW_MAP_ESTIMATES='false')
    args=[argument for key,value in env.items() for argument in ['--env',key+'='+value]]
    ref=subprocess.check_output(['git','rev-parse','--verify',(source_ref or 'HEAD')+'^{commit}'],cwd=ROOT,text=True).strip()
    api_image='roamsync-api:'+ref[:12] if source_ref else 'roamsync-api:latest'
    web_image='roamsync-web:'+ref[:12] if source_ref else 'roamsync-web:latest'
    label='roamsync.temporary='+MARKER
    try:
        docker('network','create','--label',label,NETWORK)
        docker('run','-d','--name',NAMES[3],'--label',label,'--network',NETWORK,'--network-alias','postgres',
            '--tmpfs','/var/lib/postgresql/data','--env','POSTGRES_DB=roamsync_test','--env','POSTGRES_USER=roamsync_test',
            '--env','POSTGRES_PASSWORD=roamsync_test_password','postgres:17-alpine')
        for _ in range(30):
            try:docker('exec',NAMES[3],'pg_isready','-U','roamsync_test','-d','roamsync_test');break
            except subprocess.CalledProcessError:time.sleep(1)
        else:raise RuntimeError('Rehearsal database not ready')
        docker('run','-d','--name',NAMES[2],'--label',label,'--network',NETWORK,'--network-alias','api',
            '-p','127.0.0.1:15436:8000',*args,api_image)
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:15436/health/ready',timeout=2) as response:
                    if response.status==200:break
            except Exception:time.sleep(1)
        else:raise RuntimeError('Rehearsal API not ready')
        docker('run','--rm','--label',label,'--network',NETWORK,*args,api_image,
            'uv','run','--no-sync','python','-m','app.init_checkpoints')
        docker('run','-d','--name',NAMES[1],'--label',label,'--network',NETWORK,*args,api_image,
            'uv','run','--no-sync','python','-m','app.agent_worker')
        docker('run','-d','--name',NAMES[0],'--label',label,'--network',NETWORK,'-p','127.0.0.1:17400:80',
            '--env','ROAMSYNC_INTEGRATION_TOKEN='+env['ROAMSYNC_INTEGRATION_TOKEN'],
            '--env','NGINX_ENVSUBST_FILTER=ROAMSYNC_INTEGRATION_TOKEN',web_image)
        record={'containers':{name:inspect('container',name)['Image'] for name in NAMES},
            'network':NETWORK,'expires_at':(datetime.now(UTC)+timedelta(hours=1)).isoformat(),
            'source_commit':ref,
            'resources_removed':False}
        previous.write_text(json.dumps(record,indent=2))
        print('Isolated release rehearsal ready: http://127.0.0.1:17400',flush=True)
    except BaseException:
        stop()
        raise RuntimeError('Rehearsal startup failed; resources removed; official services unchanged') from None


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['start','stop'])
    parser.add_argument('--source-ref')
    args=parser.parse_args()
    if args.action=='start':start(args.source_ref)
    else:stop()
