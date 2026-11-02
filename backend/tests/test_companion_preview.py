import json
from types import SimpleNamespace as NS
import pytest
from app.assistant_stream import PublicJsonStream, stream_sink
from app.companion_preview import eligible

def context():
    return NS(current_message='苏州适合慢慢逛吗？有哪些特色体验？',knowledge_context=[],place_context=[],
        travel_goal=NS(mutation_requested=False),read_tool_context={'capability_selection':{'intent':'direct','capabilities':[]}})

def need():
    return NS(general_knowledge_allowed=True,knowledge_required=False,source_required=False,
        live_fact_required=False,decision_history_required=False,trip_context_required=False)

def test_eligibility_is_fixed_before_generation():
    c=context();n=need();assert eligible(c,n)
    for key in ['candidate_read','completed_execution','candidate_consultation']:
        c=context();c.read_tool_context[key]={'present':True};assert not eligible(c,n)
    c=context();c.read_tool_context['capability_selection']['read_tasks']=[{}];assert not eligible(c,n)
    c=context();c.current_message='预算够吗？';assert not eligible(c,n)
    c=context();c.read_tool_context['task_context']={'single_read_task':True,'original_request':c.current_message};assert eligible(c,n)
    c.read_tool_context['task_context']['original_request']='还有别的任务';assert not eligible(c,n)

@pytest.mark.parametrize('escaped',[True,False])
def test_real_fragment_parser_screens_sentences_and_keeps_tail(escaped):
    events=[];token=stream_sink.set(events.append)
    try:
        parser=PublicJsonStream('苏州慢游',preview=True)
        raw=json.dumps({'response_text':'可以慢慢欣赏园林。园内全程平路，步行很轻松。看看花窗😀。未完成尾部',
            'suggestions':[{'response_text':'不应泄露。'}]},ensure_ascii=escaped)
        for char in raw: parser.feed(char)
    finally:stream_sink.reset(token)
    assert ''.join(e['delta'] for e in events)=='可以慢慢欣赏园林。看看花窗😀。'
    assert all(e['type']=='preview' for e in events)

def test_comma_is_not_a_submission_boundary():
    events=[];token=stream_sink.set(events.append)
    try:
        parser=PublicJsonStream(preview=True)
        parser.feed('{"response_text":"可以慢慢逛，')
        assert not events
        parser.feed('园内全程平路。"}')
        assert not events
    finally:stream_sink.reset(token)


@pytest.mark.parametrize('outcome',['stop','sensitive','content_filter','invalid','network','timeout'])
def test_provider_preview_is_revoked_on_terminal_failure_without_retry(monkeypatch,outcome):
    import asyncio
    from pydantic import SecretStr
    from app import companion_provider as provider
    from app.companion_contracts import CompanionContext, InformationNeed
    from app.schemas import TravelGoalRouting
    calls=[];events=[]
    class Client:
        async def close(self):pass
    monkeypatch.setattr(provider,'get_settings',lambda:NS(planner_api_key=SecretStr('test'),planner_model='test',planner_provider='glm'))
    monkeypatch.setattr(provider,'build_model_client',lambda _:Client())
    async def response(*args,**kwargs):
        calls.append(1)
        kwargs['on_content']('{"response_text":"可以慢慢欣赏园林。"')
        assert any(e['type']=='preview' for e in events)
        if outcome=='network':raise ConnectionError('network')
        if outcome=='timeout':raise TimeoutError()
        suffix=',"unexpected":true}' if outcome=='invalid' else '}'
        kwargs['on_content'](suffix)
        return NS(status='completed' if outcome in {'stop','invalid'} else 'incomplete',
            output_text='{"response_text":"可以慢慢欣赏园林。"'+suffix,finish_reason=outcome,usage=None)
    monkeypatch.setattr(provider,'create_model_response',response)
    c=CompanionContext(current_message='苏州适合慢慢逛吗？',travel_goal=TravelGoalRouting(
        goal_type='travel_chat',confidence=1,target_runtime='companion',mutation_requested=False,
        trip_context_required=False,knowledge_required=False,live_fact_likely_required=False),read_tool_context={'capability_selection':{'intent':'direct'}})
    token=stream_sink.set(events.append)
    try:
        if outcome=='stop':
            result=asyncio.run(provider.ModelCompanionProvider().generate(c,InformationNeed(general_knowledge_allowed=True)))
            assert result.response_text=='可以慢慢欣赏园林。'
        else:
            with pytest.raises(Exception):asyncio.run(provider.ModelCompanionProvider().generate(c,InformationNeed(general_knowledge_allowed=True)))
            assert events[-1]['type']=='preview_end'
    finally:stream_sink.reset(token)
    assert len(calls)==1
