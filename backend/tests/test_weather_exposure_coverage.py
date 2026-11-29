"""Bound identity, conditional mixed-place advice and exact-hour weather facts."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
from datetime import date

import pytest
from app.candidate_decisions import place_exposure
from app.proactive import service
from test_proactive_updates import NOW, DAY, row, weather_adapter


def lake(**changes):
    return {"name":"玄武湖景区", "longitude":118.812688, "latitude":32.069455,
        "source":{"provider":"AMap POI","url":"https://www.amap.com/search?id=B00190BBCZ"},
        "tags":["风景名胜","国家级景点"], **changes}


@pytest.mark.parametrize('changes,city',[
    ({},'南京'), ({},'南京市'),
])
def test_exact_reviewed_lake_has_only_component_authority(changes,city):
    result=place_exposure(lake(**changes),{'trip':{'destination':city}})
    assert result['hint']=='outdoor_landscape' and result['assertion_id']=='xuanwu_lake.landscape_components'
    assert 'not_whole_venue_shelter' in result['limit'] and result['source_url'].startswith('https://www.nanjing.gov.cn/')


@pytest.mark.parametrize('changes,city',[
    ({},'苏州'),({'name':'玄武湖景区游客中心'},'南京'),
    ({'source':{'provider':'user_note','url':'https://www.amap.com/search?id=B00190BBCZ'}},'南京'),
    ({'source':{'provider':'AMap POI','url':'https://www.amap.com/search?id=WRONG'}},'南京'),
    ({'longitude':119.0},'南京'),({'latitude':None},'南京'),({'longitude':'118.812688'},'南京'),
])
def test_similar_name_foreign_identity_or_invalid_location_cannot_borrow_review(changes,city):
    assert place_exposure(lake(**changes),{'trip':{'destination':city}})['hint']=='unknown'


def test_mixed_temple_is_only_provider_taxonomy_inference():
    place={'name':'任意地点','source':{'provider':'AMap POI'},'tags':['寺庙道观']}
    result=place_exposure(place)
    assert result['hint']=='mixed_visit' and result['confidence']=='low_confidence_taxonomy_inference'
    assert place_exposure(place|{'source':{'provider':'user_note'}})['hint']=='unknown'
    assert place_exposure(place|{'tags':[],'description':'全程户外'})['hint']=='unknown'
    assert place_exposure(place|{'tags':['寺庙道观','博物馆']})['hint']=='indoor_exhibition'


@pytest.mark.parametrize('probability,expected',[(80,'suggested'),(10,'no_impact')])
def test_mixed_place_checks_hours_but_never_certifies_actual_outdoor_visit(monkeypatch,probability,expected):
    import app.planning_context as context_module
    async def run():
        item=row(place_id='p',name='古鸡鸣寺',duration_minutes=60,day_id=str(uuid4()))
        monkeypatch.setattr(service,'current_rows',AsyncMock(return_value=([],{'a':item},[])))
        context={'trip':{'destination':'南京'}}
        monkeypatch.setattr(context_module,'build_planning_context',AsyncMock(return_value=SimpleNamespace(model_dump=lambda **kw:context)))
        monkeypatch.setattr(service,'scheduled_weather_places',AsyncMock(return_value={'p':{'name':'古鸡鸣寺','tags':['寺庙道观'],'source':{'provider':'AMap POI'}}}))
        record=AsyncMock();monkeypatch.setattr(service,'_record',record)
        trip=SimpleNamespace(id=uuid4(),version=1,destination='南京',timezone='Asia/Shanghai',archived_at=None,start_date=date.fromisoformat(DAY),end_date=date.fromisoformat(DAY))
        monkeypatch.setattr('app.formal_write.lock_trip',AsyncMock(return_value=trip))
        status,message=await service.check_weather(AsyncMock(),trip,'owner',now=NOW,fact_adapter=weather_adapter(False,probability))
        assert status==expected and '可能含户外环节' in message
        assert record.await_count==(1 if probability>=60 else 0)
        if record.await_count:
            evidence=record.call_args.args[5]
            assert evidence['exposures'][0]['hint']=='mixed_visit'
            assert len(evidence['facts'])==1
            assert '是否影响实际参观请先确认' in record.call_args.args[7]
    asyncio.run(run())
