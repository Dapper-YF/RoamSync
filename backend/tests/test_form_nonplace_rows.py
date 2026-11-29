import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from test_drafts import stack
from app.drafts.contracts import DraftCreate,RunRequest
from app.drafts import service as module


def generate(stack,monkeypatch,items):
    _,repo,service,_=stack
    draft=repo.create('owner',DraftCreate(city='扬州',day_count=1,requirements='12点到13点午餐留白，游览个园、何园。'))
    monkeypatch.setattr(module,'build_model_client',lambda _:SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(module,'create_model_response',AsyncMock(return_value=SimpleNamespace(status='completed',
        output_text=json.dumps({'days':[{'day_index':1,'title':'园林','items':items}]}))))
    service.generator=module.ModelDraftGenerator(SimpleNamespace(planner_model='fixture'))
    return asyncio.run(service.run('owner',draft.id,RunRequest(expected_version=draft.version,request_id=uuid4(),requirements='按原要求生成')))


@pytest.mark.parametrize('label',['午餐留白','午餐','休息','自由活动'])
def test_nonplace_rows_become_notes_and_preserve_real_place_rows(stack,monkeypatch,label):
    result=generate(stack,monkeypatch,[{'name':'个园','note':'看园林。'},
        {'name':label,'note':'12点到13点保留午餐休息时间。'},{'name':'何园','note':'下午游览。'}])
    assert result.runs[-1].status=='completed'
    assert [item.name for item in result.plan.days[0].items]==['个园','何园']
    assert '12点到13点' in result.plan.days[0].items[0].note
    assert '午餐留白' in result.requirements


def test_named_restaurant_is_not_removed_as_a_break_label(stack,monkeypatch):
    result=generate(stack,monkeypatch,[{'name':'午餐时光餐厅','note':'地点需核实。'}])
    assert result.runs[-1].status=='completed' and result.plan.days[0].items[0].name=='午餐时光餐厅'


def test_a_fresh_window_only_reply_cannot_complete_as_a_place_plan(stack,monkeypatch):
    result=generate(stack,monkeypatch,[{'name':'午餐留白','note':'12点到13点休息。'}])
    assert result.runs[-1].status=='failed' and result.plan is None
