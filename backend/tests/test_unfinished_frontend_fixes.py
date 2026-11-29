import asyncio
import json
from datetime import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from test_drafts import stack, FixtureGenerator
from test_closeout_window_edit import example, change
from app.assistant_context import ContextEnvelope
from app.conversation_candidate.commands import preview_request_source, CandidateCommand, validate_command
from app.conversation_candidate.window_edit import window_requests
from app.drafts.contracts import DraftCreate, RunRequest
from app.drafts import service as draft_service
from app.commons_images import match_subject

QINGDAO = '2026年12月13日我一个人去青岛玩一天，上午去栈桥，下午去小鱼山。上午9点半到下午4点半，午餐留1小时，市内步行，总预算600元。请先给行程候选，我确认后再保存。'
EDIT = '出门时间改到上午九点，还是下午五点半结束，其他地点、午餐、公交和800元总预算都不变。更新候选给我看，暂不保存。'


def test_partial_form_model_returns_only_day_two_and_server_keeps_day_one(stack,monkeypatch):
    _, repo, service, _ = stack
    draft = repo.create('owner',DraftCreate(city='杭州',day_count=2))
    draft = asyncio.run(service.run('owner',draft.id,RunRequest(expected_version=1,request_id=uuid4())))
    original = draft.plan.days[0].model_dump(mode='json')
    previous_day_two_places = [item.name for item in draft.plan.days[1].items]
    async def response(*args,**kwargs):
        request = json.loads(kwargs['input_text'])
        assert request['target_day_indices'] == [2]
        assert all(set(item)=={'name','note'} for day in request['previous_plan']['days'] for item in day['items'])
        assert kwargs['text_format']['schema']['properties']['days']['items']['properties']['day_index']['enum'] == [2]
        return SimpleNamespace(status='completed',output_text=json.dumps({'days':[{
            'day_index':2,'title':'运河慢游','items':[{'name':'午餐','note':'休息90分钟'}]}]}))
    monkeypatch.setattr(draft_service,'build_model_client',lambda _:SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(draft_service,'create_model_response',response)
    service.generator=draft_service.ModelDraftGenerator(SimpleNamespace(planner_model='fixture'))
    result=asyncio.run(service.run('owner',draft.id,RunRequest(expected_version=draft.version,
        request_id=uuid4(),requirements='第二天午餐休息90分钟，其余照旧。',target_day_indices=[2])))
    assert result.runs[-1].status == 'completed'
    assert result.plan.days[0].model_dump(mode='json') == original
    assert [item.name for item in result.plan.days[1].items] == previous_day_two_places
    assert result.plan.days[1].items[0].note.endswith('休息90分钟')
    assert repo.get('owner',draft.id).plan == result.plan


@pytest.mark.parametrize('days',[[1],[2,2],[1,2]])
def test_partial_model_cannot_change_another_day_or_duplicate_a_day(stack,monkeypatch,days):
    _,repo,service,_=stack
    draft=repo.create('owner',DraftCreate(city='杭州',day_count=2))
    draft=asyncio.run(service.run('owner',draft.id,RunRequest(expected_version=1,request_id=uuid4())))
    before=draft.plan.model_dump()
    monkeypatch.setattr(draft_service,'build_model_client',lambda _:SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(draft_service,'create_model_response',AsyncMock(return_value=SimpleNamespace(status='completed',
        output_text=json.dumps({'days':[{'day_index':n,'title':'越界','items':[{'name':'新地点','note':''}]} for n in days]}))))
    service.generator=draft_service.ModelDraftGenerator(SimpleNamespace(planner_model='fixture'))
    result=asyncio.run(service.run('owner',draft.id,RunRequest(expected_version=draft.version,
        request_id=uuid4(),target_day_indices=[2])))
    assert result.runs[-1].status=='failed' and result.plan.model_dump()==before


def test_preview_request_does_not_gain_future_save_authority():
    source=preview_request_source(QINGDAO)
    assert source=='请先给行程候选'
    validate_command(CandidateCommand(action='generate',source_quote=source),QINGDAO)
    with pytest.raises(ValueError):
        validate_command(CandidateCommand(action='adopt',source_quote='我确认后再保存'),QINGDAO)


@pytest.mark.parametrize('message',['如果先给行程候选','不要给行程候选','朋友说“请先给行程候选”','先给行程候选，先别生成'])
def test_no_preview_grant_from_negated_or_quoted_requests(message):
    assert preview_request_source(message) is None


def test_nanjing_edit_reuses_original_stops_and_updates_only_availability():
    windows,only=window_requests(EDIT)
    assert only and windows==[('all',{'start_time':time(9)}),('all',{'end_time':time(17,30)})]
    async def run():
        old,provider,source=example()
        result,prepared=await change(old,provider,[{'user':source}],EDIT)
        assert [i.name for day in result.plan.days for i in day.items]==[i.name for day in old.plan.days for i in day.items]
        assert all(day.start_time==time(9) and day.end_time==time(17,30) for day in result.plan.days)
        assert not prepared.coverage.blockers
    asyncio.run(run())


def test_explicit_landmark_question_does_not_select_unrelated_saved_suggestions():
    from app.companion_state import resolve_suggestions,ConversationState
    state=ConversationState(destination='南京',current_batch=['old1','old2'])
    assert resolve_suggestions('南京阅江楼的建筑外观有什么特点？尤其说说它的屋顶和临江景色。',state)==([],[])
    assert resolve_suggestions('它的建筑有什么特点？',state)[1][0].code=='ambiguous_suggestion'


def test_building_photo_rejects_a_panorama_from_the_named_viewpoint():
    assert not match_subject('阅江楼','南京','architecture','南京阅江楼上北望南京长江大桥南京西站.jpg','')
    assert not match_subject('阅江楼','南京','architecture','View_from_Yuejiang_Tower.jpg','南京阅江楼')
    assert not match_subject('阅江楼','南京','architecture','南京阅江楼外望长江.jpg','')
    assert not match_subject('阅江楼','南京','architecture','南京阅江楼 - panoramio (2).jpg','南京阅江楼')
    assert not match_subject('阅江楼','南京','architecture','《阅江楼记》碑亭正面是朱元璋的《阅江楼记》.jpg','江苏省南京市')
    assert match_subject('阅江楼','南京','architecture','阅江楼台阶下看阅江楼.jpg','江苏省南京市')
    assert match_subject('阅江楼','南京','architecture','南京阅江楼正面.jpg','楼体与屋顶')
    # A scenery request is still allowed to show the view from the tower.
    assert match_subject('阅江楼','南京','attraction','南京阅江楼上北望南京长江大桥南京西站.jpg','')


def test_selector_offers_candidate_schema_for_the_exact_qingdao_request(monkeypatch):
    from app import assistant_capabilities as module
    from app.config import get_settings
    from app.assistant_context import ContextEnvelope
    class StopBeforeModel(RuntimeError): pass
    async def response(*args,**kwargs):
        assert 'candidate_command' in kwargs['text_format']['schema']['properties']
        assert kwargs['text_format']['schema']['properties']['intent']['enum']==['create','clarify']
        raise StopBeforeModel()
    monkeypatch.setattr(module,'build_model_client',lambda _:SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(module,'create_model_response',response)
    with pytest.raises(StopBeforeModel):
        asyncio.run(module.select_capabilities(get_settings(),QINGDAO,[],ContextEnvelope()))


def test_explicit_building_correction_cannot_reuse_scenery_intent():
    from app.answer_presentation import prepare
    lookup=AsyncMock(return_value=None)
    turn={'user':'我想看南京阅江楼本身的外观，不是从楼上望出去的城市和大桥。请给一张能看到阅江楼楼体和屋顶的真实照片。',
        'assistant':'阅江楼 · 参考照片','context':{'browsing_city':'南京'},
        'visual_subjects':[{'subject':'阅江楼','city':'南京','kind':'attraction'}]}
    asyncio.run(prepare(turn,discover=lookup))
    lookup.assert_awaited_once_with('阅江楼','南京','architecture')


def test_architecture_lookup_searches_for_building_and_keeps_admission(monkeypatch):
    from app import commons_images as module
    from test_answer_presentation import file_page
    page=file_page()
    page['title']='File:南京阅江楼.jpg'
    page['imageinfo'][0]['extmetadata']['ImageDescription']['value']='南京阅江楼楼体'
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def get(self,url,*,params):
            term=params['gsrsearch']
            assert '阅江楼' in term
            assert '-intitle:楼上' in term and '-intitle:from' in term
            return SimpleNamespace(status_code=200,raise_for_status=lambda:None,
                json=lambda:{'query':{'pages':{'42':page}}})
    monkeypatch.setattr(module.httpx,'AsyncClient',lambda **kwargs:Client())
    monkeypatch.setattr(module,'_cache',module.OrderedDict())
    monkeypatch.setattr(module,'_cooldown',0)
    photo=asyncio.run(module.discover('阅江楼','南京','architecture'))
    assert photo and photo['file_title']=='File:南京阅江楼.jpg'
    assert photo['license_name']=='CC BY-SA 4.0'


def test_photo_response_does_not_expose_implementation_or_guess_delivery():
    from app.answer_presentation import display_text
    text='好的，这次专门找阅江楼本身的楼体和屋顶的实拍参考图，程序会去检索，你以界面实际显示的为准。'
    assert display_text(text,media_reply=True)==''
    assert display_text('具体显示效果以界面实际呈现为准。',media_reply=True)==''
    assert display_text('如果这次拿到的图还是偏江景，可以再指一个角度。',media_reply=True)==''


def test_exterior_request_cannot_query_a_model_label_with_building_descriptors():
    from app.answer_presentation import prepare
    lookup=AsyncMock(return_value=None)
    turn={'user':'我想看南京阅江楼本身的外观，不是从楼上望出去的城市和大桥。请给一张能看到阅江楼楼体和屋顶的真实照片。',
        'assistant':'阅江楼楼体的实拍参考图。','context':{'browsing_city':'南京'},
        'visual_subjects':[{'subject':'阅江楼楼体','city':'南京','kind':'architecture'}]}
    asyncio.run(prepare(turn,discover=lookup))
    lookup.assert_awaited_once_with('阅江楼','南京','architecture')


def test_terse_photo_followup_retains_literal_building_name_and_framing():
    from app.assistant_images import photo_followup_context
    previous={'user':'我想看南京阅江楼本身的外观，不是从楼上望出去的城市和大桥。请给一张能看到阅江楼楼体和屋顶的真实照片。'}
    assert photo_followup_context([previous],ContextEnvelope(browsing_city='南京'),
        '可以给我一张真实的照片看看吗？')==[{'subject':'阅江楼','city':'南京','kind':'architecture'}]
