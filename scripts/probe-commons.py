"""Small source-connectivity probe; no model call or business write."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
for item in json.loads(subprocess.check_output(['docker','inspect','roamsync-api']))[0]['Config']['Env']:
    key,value=item.split('=',1)
    if key.lower() in {'http_proxy','https_proxy','no_proxy'}:
        os.environ[key]=value.replace('host.docker.internal','127.0.0.1')
from app.commons_images import discover

async def run():
    rows=[]
    for subject,city,kind in [('拙政园','苏州','attraction'),('牛油火锅','成都','food'),('串串香','成都','food')]:
        start=time.monotonic()
        diagnostics=[]
        photo=await discover(subject,city,kind,diagnostics=diagnostics)
        rows.append({'subject':subject,'seconds':round(time.monotonic()-start,3),'image':photo,'diagnostics':diagnostics})
    out=ROOT/'artifacts/rich-content-20261031'
    out.mkdir(exist_ok=True)
    (out/f'commons-probe-{time.time_ns()}.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rows,ensure_ascii=True,indent=2))
if __name__=='__main__':
    asyncio.run(run())
