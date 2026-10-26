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
