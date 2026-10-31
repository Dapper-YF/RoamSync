"""Frozen provider response replay, not a live Planner acceptance claim."""
import asyncio,json,sys,subprocess,traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
OUT=ROOT/'artifacts/rich-content-final-20261031';OUT.mkdir(exist_ok=True)
from app.assistant_context import ContextEnvelope
from app.config import Settings
from app import assistant_capabilities as selector
source=json.loads((ROOT/'artifacts/rich-content-20261031/planner-first.json').read_text(encoding='utf-8'))
result=json.loads((ROOT/'artifacts/rich-content-20261031/planner-clarified.json').read_text(encoding='utf-8'))
raw=json.loads((ROOT/'artifacts/rich-content-20261031/live-model-records.json').read_text(encoding='utf-8'))[-1]['raw']
message=result['messages'][-1]['user']
history=source['messages']
envelope=ContextEnvelope.model_validate(source['messages'][-1]['context'])
settings=Settings(planner_api_key='frozen-replay-not-a-key',planner_model='frozen')
selector.build_model_client=lambda settings:SimpleNamespace(close=AsyncMock())
selector.create_model_response=AsyncMock(return_value=SimpleNamespace(status='completed',output_text=raw))
async def run():
    rows=[]
    original=selector.__file__
    for ref in ['02e0d8b','HEAD']:
        # Execute only the selector module from Git in its canonical package;
        # dependencies are byte-identical for this selection validation path.
        code=subprocess.check_output(['git','show',ref+':backend/app/assistant_capabilities.py'],cwd=ROOT).decode('utf-8')
        saved=dict(selector.__dict__)
        exec(compile(code,ref+'/assistant_capabilities.py','exec'),selector.__dict__)
        selector.build_model_client=lambda settings:SimpleNamespace(close=AsyncMock())
        selector.create_model_response=AsyncMock(return_value=SimpleNamespace(status='completed',output_text=raw))
        try:
            value=await selector.select_capabilities(settings,message,history,envelope.model_copy(deep=True))
            rows.append({'ref':ref,'result':value.model_dump(mode='json')})
        except Exception as exc:
            rows.append({'ref':ref,'type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc()})
        selector.__dict__.update(saved)
    (OUT/'selector-baseline-compare.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rows,ensure_ascii=True,indent=2))
asyncio.run(run())
