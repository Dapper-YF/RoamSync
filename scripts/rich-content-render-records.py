"""Re-render recorded real replies with current media policy; no model/SQL calls."""
import asyncio,json,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
OUT=ROOT/'artifacts/rich-content-final-20261031';OUT.mkdir(exist_ok=True)
# Network config only, never log values or inherit a database destination.
for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
    if line.startswith('CONTAINER_HTTPS_PROXY='):
        os.environ['HTTPS_PROXY']=line.split('=',1)[1].strip().replace('host.docker.internal','127.0.0.1')
from app.answer_presentation import prepare
async def run():
    for name in ['destination-recheck','map-recheck','feelings-first','food-first']:
        source=json.loads((ROOT/f'artifacts/rich-content-20261031/{name}.json').read_text(encoding='utf-8'))
        if name in ['feelings-first','food-first']:
            source['messages'][-1]['presentation']=await prepare(source['messages'][-1])
        (OUT/f'{name}.json').write_text(json.dumps(source,ensure_ascii=False,indent=2),encoding='utf-8')
        print(name,source['messages'][-1]['presentation'].get('inserts'))
asyncio.run(run())
