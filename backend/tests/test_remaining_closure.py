"""Unclosed UI error feedback and live-weather bad cases."""
import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from openai import APIConnectionError, APIStatusError, APITimeoutError
from pydantic import BaseModel, ValidationError

from app.assistant_reliability import failure_message
from app.companion_facts import forecast_location_mentions, time_window

WEATHER = '请查一下南京明天上午十点到下午四点的天气预报，告诉我降雨概率和气温，不要生成或修改行程。'


@pytest.mark.parametrize('question,city', [
    (WEATHER,'南京'),
    ('只查南京明天上午的天气。','南京'),
    ('南昌明天9点半到16点天气，告诉我气温。','南昌'),
    ('苏州明天十点天气，告诉我降雨概率。','苏州'),
    ('今天景德镇天气，请说说降雨概率和气温。','景德镇'),
])
def test_weather_metrics_and_clock_words_cannot_create_another_city(question,city):
    assert forecast_location_mentions(question,statement=True)==[city]


@pytest.mark.parametrize('clock',['十点','九点半','10:30','9点','上午十点到下午四点'])
def test_arbitrary_clock_cannot_silently_become_all_day(clock):
    window,message,clarify=time_window('南京明天'+clock+'天气','Asia/Shanghai',datetime(2026,11,11,tzinfo=UTC))
    assert window is not None and not clarify and not message
    assert (window[1]-window[0]).total_seconds()<24*3600


def test_new_unknown_weather_city_never_borrows_previous_city():
    from test_forecast_city_resolution import city_tool
    async def run():
        tool,calls,_=city_tool(mode='empty')
        tool.location_extractor=AsyncMock(return_value=[])
        plan=await tool.plan_forecast('不存在城明天天气，告诉我降雨概率和气温。','南京',[{'user':'南京天气'}])
        assert calls==['不存在城'] and not plan.requirements
        assert '不存在城' in plan.message
    asyncio.run(run())


def connection_error():
    error=APIConnectionError(request=httpx.Request('POST','https://provider.invalid/private?token=SECRET'))
    error.__cause__=ConnectionRefusedError('SECRET network detail')
    return error


@pytest.mark.parametrize('error,expected',[
    (connection_error(),'连接'),
    (APITimeoutError(httpx.Request('POST','https://provider.invalid')),'超时'),
    (APIStatusError('SECRET body',response=httpx.Response(429,request=httpx.Request('POST','https://provider.invalid')),body=None),'繁忙'),
    (APIStatusError('SECRET body',response=httpx.Response(401,request=httpx.Request('POST','https://provider.invalid')),body=None),'配置'),
    (APIStatusError('SECRET body',response=httpx.Response(503,request=httpx.Request('POST','https://provider.invalid')),body=None),'暂时不可用'),
])
def test_failure_feedback_explains_known_cause_without_provider_payload(error,expected):
    message=failure_message(error)
    assert expected in message and '问题已保留' in message and '重试回答' in message
    assert 'SECRET' not in message and 'provider.invalid' not in message


def test_invalid_output_feedback_does_not_expose_rejected_model_input():
    class StrictReply(BaseModel):
        count:int
    with pytest.raises(ValidationError) as caught:
        StrictReply(count='SECRET')
    text=failure_message(caught.value)
    assert '内容不完整' in text and 'SECRET' not in text


@pytest.mark.parametrize('message',['介绍南京的旅行体验。','帮我生成南京一日行程。'])
def test_persisted_turn_keeps_original_question_and_connection_reason(message,monkeypatch):
    from app.assistant_turn import semantic_turn
    from app.assistant_capabilities import CapabilityDecision
    row=SimpleNamespace(id=uuid4(),trip_id=None,pending_action=None,latest_run_id=None,messages=[],applied_actions={})
    db=AsyncMock();db.scalar.return_value=row
    async def selector(*args):
        if '生成' in message:
            raise connection_error()
        return CapabilityDecision(intent='direct',reason_code='stable_knowledge')
    monkeypatch.setattr('app.assistant_turn.answer_with_capabilities',AsyncMock(side_effect=connection_error()))
    async def run():
        result,_,_=await semantic_turn(db,row.id,message,uuid4(),{'topic_id':'failure-test'},
            SimpleNamespace(owner=None),SimpleNamespace(saved_intentions_enabled=False),selector)
        turn=result.messages[-1]
        assert turn['user']==message and '连接 AI 服务' in turn['assistant']
        assert '请求解析未通过' not in turn['assistant'] and 'SECRET' not in turn['assistant']
        assert turn['execution_summary']['answer_status']=='failed'
        assert result.pending_action is None and result.trip_id is None
        assert db.commit.await_count>0
    asyncio.run(run())


def reviewed_page():
    from test_answer_presentation import file_page
    p=file_page(sha1='365b21090cd2485c896ec3f830a23da5a7c50c2e')
    p['pageid']=8222353
    p['title']='File:Yuanxiangtang of Zhuozhengyuan Suzhou 4th Aug 2006.jpg'
    p['imageinfo'][0]['extmetadata']['ImageDescription']['value']='苏州拙政园中部远香堂南'
    return p


def test_reviewed_building_photo_is_bound_to_bytes_and_current_license():
    from copy import deepcopy
    from app.commons_images import admit
    good=reviewed_page()
    photo=admit(good,'远香堂','苏州','architecture')
    assert photo and photo['match_evidence']['framing_basis']=='reviewed_scene_sha1'
    for change in ('sha','id','license','viewpoint'):
        page=deepcopy(good)
        if change=='sha':page['imageinfo'][0]['sha1']='b'*40
        if change=='id':page['pageid']=42
        if change=='license':page['imageinfo'][0]['extmetadata']['LicenseUrl']['value']='https://unapproved.invalid'
        if change=='viewpoint':page['imageinfo'][0]['extmetadata']['ImageDescription']['value']='从远香堂内向外看苏州园林'
        assert not admit(page,'远香堂','苏州','architecture')
    assert not admit(good,'远香堂','杭州','architecture')
    assert not admit(good,'平江路','苏州','architecture')


def test_reviewed_lookup_fetches_current_metadata_without_title_language_dependency(monkeypatch):
    from app import commons_images as module
    original=httpx.AsyncClient
    calls=[]
    def respond(request):
        calls.append(dict(request.url.params))
        assert request.url.params['pageids']=='8222353'
        return httpx.Response(200,json={'query':{'pages':{'8222353':reviewed_page()}}})
    monkeypatch.setattr(module.httpx,'AsyncClient',lambda **kwargs:original(**kwargs,transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(module,'_cache',module.OrderedDict())
    monkeypatch.setattr(module,'_cooldown',0)
    photo=asyncio.run(module.discover('远香堂','苏州','architecture'))
    assert photo and len(calls)==1 and 'extmetadata' in calls[0]['iiprop']
