"""Opt-in synthetic evaluation. No database, writes, tools, or private reasoning.

Records the real answer provider, deterministic control and display projection.
This is an answer-path experiment, NOT an end-to-end routing/UI acceptance.
Run from backend: python -m scripts.reply_quality_layers baseline|after
"""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import time

from app.config import Settings
import app.companion_provider as provider_module
from app.companion_contracts import CompanionContext, InformationNeed
from app.companion_answer_reliability import control_draft
from app.answer_presentation import display_text
from app.travel_goal_router import route_travel_goal

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/reply-quality-20261117'
CASES = [
    ('preference', '苏州', [
        '我在上海，喜欢园林和老街。苏州和杭州哪边更适合我？先比较，不排日程。',
        '我不喜欢甜口，前面说上海只是出发地。请按我的兴趣重新说说怎么选。',
        '我不想去太商业化的景点，仍然想出去逛，苏州适合我吗？']),
    ('selection', '苏州', [
        '苏州推荐两个园林，我喜欢看植物和造景，想慢慢逛。说说区别，先不用排行程。',
        '这些理由换个园林名字也成立，能说出具体差别吗？不确定的别编。',
        '今天不想出门了，先休息，不用推荐替代地点。']),
]

async def run_case(name, city, questions):
    history, records = [], []
    for question in questions:
        provider = provider_module.ModelCompanionProvider(capture_visible_outputs=True)
        context = CompanionContext(current_message=question, current_destination=city,
            recent_turns=history, assistant_context={'browsing_city': city},
            travel_goal=route_travel_goal(question, history))
        record = {'scenario':name, 'user':question, 'context':context.model_dump(mode='json')}
        started = time.monotonic()
        try:
            raw = await asyncio.wait_for(provider.generate(context, InformationNeed(general_knowledge_allowed=True)), 120)
            controlled, issues = control_draft(raw, question, context, check_prose_completion=True)
            final = display_text(controlled.response_text)
            record.update(provider_draft=raw.model_dump(mode='json'), controlled=controlled.model_dump(mode='json'),
                display_projection=final, issues=issues)
            history.append({'user':question, 'assistant':final})
        except Exception as exc:
            record['error_type'] = type(exc).__name__
            # No guessed assistant answer or successful retry in the history.
            history.append({'user':question, 'assistant':''})
        record.update(seconds=round(time.monotonic()-started,2), observations=provider.observations)
        records.append(record)
        print(json.dumps({'scenario':name,'turn':len(records),'seconds':record['seconds'],
            'error':record.get('error_type'), 'issues':record.get('issues',[])}, ensure_ascii=False),flush=True)
    return records

async def main():
    phase = sys.argv[1]
    if phase not in {'baseline','baseline-local','after'}: raise ValueError('phase')
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / (phase+'.json')
    if target.exists(): raise RuntimeError('Do not overwrite an observed run')
    settings = Settings(_env_file=ROOT/'.env')
    if phase != 'baseline':
        settings.planner_proxy_url = settings.planner_proxy_url.replace('host.docker.internal', '127.0.0.1')
    if phase == 'baseline-local':
        import runpy
        provider_module.CONVERSATIONAL_STYLE = runpy.run_path(str(OUT/'before/assistant_style.py'))['CONVERSATIONAL_STYLE']
        # Baseline of the recommendation selector is restored in memory only.
        import app.companion_recommendations as recommendations
        source = (ROOT/'backend/app/companion_recommendations.py').read_text(encoding='utf-8')
        source = source.replace('为什么|为何|区别|差别|理由|特点|历史', '为什么|为何|历史')
        exec(compile(source, str(ROOT/'backend/app/companion_recommendations.py'), 'exec'), recommendations.__dict__)
    if not settings.planner_api_key.get_secret_value() or not settings.planner_model:
        raise RuntimeError('Configured real provider required')
    provider_module.get_settings = lambda: settings
    files=['assistant_style.py','assistant_practical.py','companion_answer_reliability.py','companion_recommendations.py']
    sources={name:hashlib.sha256((ROOT/'backend/app'/name).read_bytes()).hexdigest() for name in files}
    results=await asyncio.gather(*(run_case(*case) for case in CASES))
    target.write_text(json.dumps({'scope':'answer provider -> control -> display projection; no router/UI execution',
        'provider':settings.planner_provider,'model':settings.planner_model,'source_hashes':sources,
        'records':[r for group in results for r in group]},ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
