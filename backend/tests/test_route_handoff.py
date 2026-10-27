import asyncio
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock

from app.assistant_capabilities import CapabilityDecision, route_answer
from app.assistant_context import ContextEnvelope


def test_route_followup_reads_server_measurement_and_keeps_destination_identity():
    reference=uuid4()
    destination=uuid4()
    route={'mode':'walk','duration_seconds':5280,'distance_meters':6200,
        'destination':{'longitude':104.1,'latitude':30.6}}
    port=SimpleNamespace(service=SimpleNamespace(read_route=lambda ref:route if ref==reference else None),
        get_place=AsyncMock(return_value=SimpleNamespace(longitude=104.1,latitude=30.6)))
    envelope=ContextEnvelope(route_reference=reference,discussing_place_id=destination)
    async def run():
        answer,status=await route_answer(CapabilityDecision(intent='route',reason_code='route_requested'),envelope,port,
            request='刚才这条路线控制在20分钟以内可以吗？')
        assert status=='complete' and '88分钟' in answer['assistant'] and '超过你20分钟' in answer['assistant']
        assert '起点和终点' not in answer['assistant']
        port.get_place.return_value=SimpleNamespace(longitude=105,latitude=31)
        answer,status=await route_answer(CapabilityDecision(intent='route',reason_code='route_requested'),envelope,port)
        assert status=='partial' and '88分钟' not in answer['assistant']
        answer,status=await route_answer(CapabilityDecision(intent='route',reason_code='route_requested'),
            envelope.model_copy(update={'route_reference':uuid4()}),port)
        assert status=='partial' and '重新查询' in answer['assistant']
    asyncio.run(run())


def test_transit_followup_answers_available_time_without_recommending_transit_again():
    route={'mode':'transit','duration_seconds':2880,'distance_meters':6200,
        'destination':{'longitude':104.1,'latitude':30.6}}
    port=SimpleNamespace(service=SimpleNamespace(read_route=lambda ref:route))
    envelope=ContextEnvelope(route_reference=uuid4())
    async def run():
        for question in ('我只有20分钟，刚查的公交路线来得及吗？','还剩20分钟能到吗？','这段20分钟以内可以赶到吗？'):
            answer,status=await route_answer(CapabilityDecision(intent='route',reason_code='route_requested'),envelope,port,request=question)
            assert status=='complete' and '来不及' in answer['assistant'] and '48分钟' in answer['assistant']
            assert '改查公共交通' not in answer['assistant'] and '步行' not in answer['assistant'].split('这是刚才')[0]
        answer,_=await route_answer(CapabilityDecision(intent='route',reason_code='route_requested'),envelope,port,request='我只有60分钟，能到吗？')
        assert '符合你60分钟' in answer['assistant'] and '不能保证准时' in answer['assistant']
        answer,_=await route_answer(CapabilityDecision(intent='route',reason_code='route_requested'),envelope,port,request='只有20分钟，最多30分钟，能到吗？')
        assert '请确认以哪个为准' in answer['assistant'] and '来不及' not in answer['assistant']
    asyncio.run(run())
