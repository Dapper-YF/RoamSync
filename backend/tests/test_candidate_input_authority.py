import asyncio
from datetime import datetime, UTC, timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from app.drafts.contracts import DraftPlan
from app.place_content.contracts import Place
from app.conversation_candidate.service import resolve_plan


def plan(item):
    return DraftPlan.model_validate({"schema_version":2,"schedule_constraints":{
        "start_date":"2026-11-09","daily_start_time":"10:00","daily_end_time":"18:00","transport_mode":"walk"},
        "days":[{"day_index":1,"title":"一天","items":[item]}]})


@pytest.mark.parametrize('change',[None,'duration_minutes','item_ref','name'])
def test_retained_proposed_meal_keeps_user_duration_evidence(change):
    from app.drafts.contracts import DraftItem
    identity=uuid4();now=datetime.now(UTC)
    park=Place(ref={'place_id':identity,'external_ref':{'provider_place_id':'park'}},name='人民公园',category='attraction',city='成都',
        location={'longitude':104,'latitude':30},source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    old=plan({'item_ref':'lunch','kind':'meal','name':'午餐','duration_minutes':60,'duration_source':'user_explicit',
        'selection_origin':'assistant_proposal','source_quote':'去人民公园，中午留一小时吃饭'})
    old.days[0].items.append(DraftItem(item_ref='park',kind='visit',name='人民公园',duration_minutes=90,
        duration_source='planning_allocation',source_quote='去人民公园',place_id=identity,provider_place_id='park',identity_status='provider_confirmed'))
    incoming=old.model_copy(deep=True)
    if change:
        setattr(incoming.days[0].items[0],change,{'duration_minutes':90,'item_ref':'other','name':'晚餐'}[change])
    class Places:
        async def get_place(self,place_id,**kwargs):return park
    request=resolve_plan(incoming,'成都',SimpleNamespace(service=Places()),[{'user':'去人民公园，中午留一小时吃饭'}],
        '请调整候选，只预览不保存',allow_suggestions=True,proposal_source='请调整候选',trusted_plan=old)
    if change:
        with pytest.raises(ValueError,match='指定时长'):asyncio.run(request)
    else:
        result=asyncio.run(request)
        assert result.days[0].items[0].source_quote==old.days[0].items[0].source_quote
        assert result.days[0].items[0].duration_minutes==60


def test_local_preview_preserves_server_displayed_window_start():
    from datetime import time
    from app.drafts.contracts import Draft
    from app.draft_promotion.contracts import PreviewRequest
    from app.draft_promotion.preparation import prepare
    p = plan({'item_ref':'lunch','kind':'meal','name':'午餐','duration_minutes':60,
        'duration_source':'user_explicit','source_quote':'午餐一小时'})
    now = datetime.now(UTC)
    draft = Draft(schema_version=2, id=uuid4(), city='成都', title='候选', day_count=1, version=1,
        requirements='', status='active', saved=False, runs=[], updated_at=now, plan=p)
    result = asyncio.run(prepare(draft, PreviewRequest(expected_version=1,start_date=p.schedule_constraints.start_date),
        SimpleNamespace(), preserved_starts={'lunch':time(12)}))
    assert result.windows[0].start_time == time(12)
    assert result.windows[0].end_time == time(13)


@pytest.mark.parametrize('request_text,minutes,expected',[
    ('上午去博物馆',90,'planning_allocation'),
    ('上午去博物馆停留60分钟',60,'user_explicit'),
    ('上午去博物馆停留60分钟',90,'reject'),
])
def test_time_provenance_in_new_preview_is_independent_of_place_selection(request_text,minutes,expected):
    from unittest.mock import AsyncMock
    now = datetime.now(UTC)
    museum = Place(ref={'place_id':uuid4(),'external_ref':{'provider_place_id':'m'}},name='博物馆',
        city='厦门',category='attraction',location={'longitude':118,'latitude':24},
        source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    service = SimpleNamespace(search=AsyncMock(return_value=SimpleNamespace(items=[museum])))
    proposed = plan({'item_ref':'m','name':'博物馆','duration_minutes':minutes,'duration_source':'user_explicit','source_quote':request_text})
    result = resolve_plan(proposed,'厦门',SimpleNamespace(service=service),[],request_text,allow_suggestions=True)
    if expected=='reject':
        with pytest.raises(ValueError,match='明确要求不一致'):
            asyncio.run(result)
    else:
        item = asyncio.run(result).days[0].items[0]
        assert (item.duration_source,item.duration_minutes,item.selection_origin)==(expected,minutes,'user_explicit')


def test_explicit_interval_is_valid_duration_evidence():
    value=plan({"item_ref":"lunch","kind":"meal","name":"午餐","start_time":"12:00","end_time":"13:00",
        "duration_minutes":60,"duration_source":"user_explicit","source_quote":"12:00至13:00保留午餐"})
    result=asyncio.run(resolve_plan(value,"成都",SimpleNamespace(),[],"12:00至13:00保留午餐"))
    assert result.days[0].items[0].duration_minutes==60


def test_model_finish_clock_cannot_replace_user_available_day_boundary():
    value=plan({"item_ref":"lunch","kind":"meal","name":"午餐","duration_minutes":60,"source_quote":"中午留一小时吃饭"})
    value.days[0].start_time=datetime.strptime("10:00","%H:%M").time()
    value.days[0].end_time=datetime.strptime("15:30","%H:%M").time()
    result=asyncio.run(resolve_plan(value,"成都",SimpleNamespace(),[],"10点出发，18点前结束，中午留一小时吃饭"))
    assert result.days[0].start_time is None and result.days[0].end_time is None
    assert result.schedule_constraints.daily_end_time.hour==18


@pytest.mark.parametrize("proposed", ["成都人民公园", "人民公园（小南街8号）"])
def test_confirmed_place_not_dropped_when_model_adds_city_prefix(proposed):
    identity=uuid4();now=datetime.now(UTC)
    park=Place(ref={"place_id":identity,"external_ref":{"provider_place_id":"fixture"}},name="人民公园",address="小南街8号(地铁站附近)",category="attraction",city="成都市",
        location={"longitude":104,"latitude":30},source={"source_url":"https://fixture.invalid","fetched_at":now,"expires_at":now+timedelta(hours=1)})
    class Places:
        async def get_place(self, place_id, **kwargs):
            assert place_id==identity
            return park
        async def search(self,*args):
            raise AssertionError("verified identity must not be searched again")
    history=[{"user":"人民公园，小南街8号", "place_cards":[{"place":{"place_id":str(identity),"name":"人民公园","address":park.address,"city":"成都市"}}]}]
    value=plan({"item_ref":"park","name":proposed,"duration_minutes":90,"duration_source":"planning_allocation"})
    result=asyncio.run(resolve_plan(value,"成都",SimpleNamespace(service=Places()),history,"只排人民公园"))
    assert result.days[0].items[0].place_id==identity
    assert result.days[0].items[0].name=="人民公园"


def test_decorated_address_cannot_borrow_another_branch_identity():
    from app.conversation_candidate.service import proposed_name_matches
    ref={"name":"人民公园","address":"小南街8号"}
    assert not proposed_name_matches("人民公园（北京路88号）",ref,"成都","北京路88号")
    assert not proposed_name_matches("人民公园（小南街8号）",ref,"成都","去人民公园")


def test_literal_name_and_address_can_resolve_without_prior_consultation():
    from app.place_content.contracts import SearchResponse
    now=datetime.now(UTC);identity=uuid4()
    park=Place(ref={"place_id":identity,"external_ref":{"provider_place_id":"fixture"}},name="人民公园",address="小南街8号",category="attraction",city="成都市",
        location={"longitude":104,"latitude":30},source={"source_url":"https://fixture.invalid","fetched_at":now,"expires_at":now+timedelta(hours=1)})
    class Places:
        async def search(self, query):
            assert query.query=="人民公园" and query.category is None
            return SearchResponse(items=[park],page=1,page_size=12,status="ok")
    value=plan({"item_ref":"park","name":"人民公园（小南街8号）","duration_minutes":90})
    result=asyncio.run(resolve_plan(value,"成都",SimpleNamespace(service=Places()),[],"只去人民公园，小南街8号的那个"))
    assert result.days[0].items[0].place_id==identity
    with pytest.raises(ValueError):
        asyncio.run(resolve_plan(value,"成都",SimpleNamespace(service=Places()),[],"不要去人民公园，小南街8号的那个"))
    with pytest.raises(ValueError):
        asyncio.run(resolve_plan(value,"成都",SimpleNamespace(service=Places()),[],"不去人民公园，小南街8号的那个"))
    with pytest.raises(ValueError):
        asyncio.run(resolve_plan(value,"成都",SimpleNamespace(service=Places()),[],"人民公园只作备选，小南街8号的那个"))


def test_search_name_mismatch_requests_provider_identity_instead_of_guessing():
    from app.place_content.contracts import SearchResponse
    now=datetime.now(UTC)
    temple=Place(ref={"place_id":uuid4(),"external_ref":{"provider_place_id":"fixture-temple"}},
        name="古鸡鸣寺",address="鸡鸣寺路1号钟山风景名胜区玄武湖景区内西南侧",
        category="attraction",city="南京市",location={"longitude":118.795,"latitude":32.061},
        source={"source_url":"https://fixture.invalid","fetched_at":now,"expires_at":now+timedelta(hours=1)})
    station=temple.model_copy(update={"name":"鸡鸣寺(地铁站)","category":"other"})
    class Places:
        async def search(self, query):
            return SearchResponse(items=[temple,station],page=1,page_size=12,status="ok")
    value=plan({"item_ref":"temple","name":"鸡鸣寺","duration_minutes":90,
        "source_quote":"去鸡鸣寺"})
    with pytest.raises(ValueError, match="古鸡鸣寺.*鸡鸣寺路1号") as caught:
        asyncio.run(resolve_plan(value,"南京",SimpleNamespace(service=Places()),[],"去鸡鸣寺"))
    assert "地铁站" not in str(caught.value)
    confirmed=plan({"item_ref":"temple","name":"古鸡鸣寺","duration_minutes":90,
        "source_quote":"选择古鸡鸣寺，地址鸡鸣寺路1号钟山风景名胜区玄武湖景区内西南侧"})
    result=asyncio.run(resolve_plan(confirmed,"南京",SimpleNamespace(service=Places()),[],
        "选择古鸡鸣寺，地址鸡鸣寺路1号钟山风景名胜区玄武湖景区内西南侧"))
    assert result.days[0].items[0].place_id==temple.ref.place_id


def test_prior_hard_requirement_reaches_preparation_without_selector_repeating_it():
    from app.assistant_context import ContextEnvelope
    from app.assistant_capabilities import CapabilityDecision
    from app.requirements import capture_explicit_requirements
    from app.conversation_candidate.service import build_candidate
    from datetime import date
    message="请创建成都2026-11-09开始、玩1天的安排，10:00出发18:00结束，步行，中午留一小时吃饭"
    value=plan({"item_ref":"lunch","kind":"meal","name":"午餐","start_time":"12:00","end_time":"13:00",
        "duration_minutes":60,"duration_source":"planning_allocation","source_quote":"中午留一小时吃饭"})
    records=capture_explicit_requirements([],"全程不能走台阶",scope={"kind":"topic","topic_id":"test","city":"成都"},source_ref="earlier-message",force=True)
    envelope=ContextEnvelope(topic_id="test",requirement_records=records)
    decision=CapabilityDecision(intent="create",city="成都",reason_code="explicit_write",authorization_quote=message,
        candidate_command={"action":"generate","source_quote":message,"plan":value.model_dump(mode="json")})
    draft,prepared=asyncio.run(build_candidate(decision.candidate_command,decision,message,[],envelope,
        SimpleNamespace(service=SimpleNamespace()),None,today=date(2026,10,24)))
    assert any(r["source"]["ref"]=="earlier-message" and r["strength"]=="hard" for r in draft.requirement_records)
    assert any("全程不能走台阶" in issue for issue in prepared.coverage.blockers)


def test_retained_server_identity_ignores_model_id_and_does_not_search():
    identity=uuid4(); now=datetime.now(UTC)
    park=Place(ref={'place_id':identity,'external_ref':{'provider_place_id':'park'}},name='人民公园',category='attraction',city='成都',location={'longitude':104,'latitude':30},source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    old=plan({'item_ref':'park','name':'人民公园','duration_minutes':90,'selection_origin':'assistant_proposal','source_quote':'规划成都','place_id':identity,'provider_place_id':'park','identity_status':'provider_confirmed'})
    incoming=old.model_copy(deep=True)
    incoming.days[0].items[0].place_id=uuid4()
    class Places:
        async def get_place(self, place_id, **kwargs):
            assert place_id == identity
            return park
        async def search(self, query):
            raise AssertionError('retained identity must not be reselected by search')
    actual=asyncio.run(resolve_plan(incoming,'成都',SimpleNamespace(service=Places()),[], '改成公交',allow_suggestions=True,trusted_plan=old))
    assert actual.days[0].items[0].place_id == identity


def test_replacement_cannot_borrow_old_identity_with_reused_ref():
    from app.place_content.contracts import SearchResponse
    identity=uuid4(); now=datetime.now(UTC)
    replacement=Place(ref={'place_id':identity,'external_ref':{'provider_place_id':'museum'}},name='成都博物馆',category='attraction',city='成都',location={'longitude':104,'latitude':30},source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    old=plan({'item_ref':'park','name':'人民公园','duration_minutes':90,'place_id':uuid4(),'identity_status':'provider_confirmed'})
    incoming=old.model_copy(deep=True)
    incoming.days[0].items[0].name='成都博物馆'
    class Places:
        async def get_place(self, *args, **kwargs):
            raise AssertionError('new venue cannot inherit old ID')
        async def search(self, query):
            assert query.query == '成都博物馆'
            return SearchResponse(items=[replacement],page=1,page_size=12,status='ok')
    actual=asyncio.run(resolve_plan(incoming,'成都',SimpleNamespace(service=Places()),[], '换成成都博物馆',trusted_plan=old))
    assert actual.days[0].items[0].place_id == identity


def test_generated_scenic_suffix_uses_exact_venue_not_subsites():
    from app.place_content.contracts import SearchResponse
    now=datetime.now(UTC)
    def place(name):
        return Place(ref={'place_id':uuid4(),'external_ref':{'provider_place_id':name}},name=name,category='attraction',city='连云港市',location={'longitude':119,'latitude':34},source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    venue=place('孔望山')
    class Places:
        async def search(self, query):
            return SearchResponse(items=[place('孔望山风景区导览图'),place('孔望山停车场'),venue],page=1,page_size=12,status='ok')
    value=plan({'item_ref':'mountain','name':'孔望山风景区','duration_minutes':90,'selection_origin':'assistant_proposal'})
    actual=asyncio.run(resolve_plan(value,'连云港',SimpleNamespace(service=Places()),[],'规划连云港',allow_suggestions=True))
    assert actual.days[0].items[0].name == '孔望山'
    assert actual.days[0].items[0].place_id == venue.ref.place_id


def test_explicit_retained_identity_without_history_cards():
    identity=uuid4(); now=datetime.now(UTC)
    park=Place(ref={'place_id':identity,'external_ref':{'provider_place_id':'park'}},name='人民公园',category='attraction',city='成都',location={'longitude':104,'latitude':30},source={'source_url':'https://fixture.invalid','fetched_at':now,'expires_at':now+timedelta(hours=1)})
    old=plan({'item_ref':'park','name':'人民公园','duration_minutes':90,'place_id':identity,'identity_status':'provider_confirmed'})
    class Places:
        async def get_place(self, place_id, **kwargs): return park
        async def search(self, query): raise AssertionError('no name re-search')
    actual=asyncio.run(resolve_plan(old,'成都',SimpleNamespace(service=Places()),[],'改成公交',trusted_plan=old))
    assert actual.days[0].items[0].place_id == identity
