import asyncio
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4
from datetime import date, datetime, timedelta, UTC
import pytest

from app.conversation_candidate.repair import validate_repair, proposal_to_remove
from app.conversation_candidate.service import resolve_plan
from app.drafts.contracts import DraftPlan
from app.place_content.contracts import Place, SearchResponse


def plan():
    return DraftPlan.model_validate({'schema_version':2,'schedule_constraints':{
        'start_date':'2026-11-01','daily_start_time':'09:00','daily_end_time':'18:00','transport_mode':'walk'},
        'days':[{'day_index':1,'title':'老城','items':[
            {'item_ref':'temple','kind':'visit','name':'开元寺','duration_minutes':90,'selection_origin':'user_explicit','source_quote':'开元寺停留90分钟'},
            {'item_ref':'food','kind':'meal','name':'西街','duration_minutes':60,'selection_origin':'assistant_proposal'},
            {'item_ref':'lunch','kind':'meal','name':'午餐与休息','duration_minutes':60,'selection_origin':'assistant_proposal'}]}]})


@pytest.mark.parametrize('street',['西街','文殊院街'])
def test_named_food_area_cannot_bypass_place_and_route_identity_as_a_meal_window(street):
    searched=[];now=datetime.now(UTC)
    class Places:
        async def search(self,query):
            searched.append(query.query)
            item=Place(ref={'place_id':uuid4(),'external_ref':{'provider_place_id':query.query}},name=query.query,city='泉州市',category='attraction',
                location={'longitude':118.58,'latitude':24.91},source={'source_url':'https://amap.com','fetched_at':now,'expires_at':now+timedelta(hours=1)})
            return SearchResponse(status='ok',items=[item],total=1,page=1,page_size=12)
    value=plan();value.days[0].items[1].name=street
    result=asyncio.run(resolve_plan(value,'泉州',SimpleNamespace(service=Places()),[],
        '帮我规划泉州一天，开元寺停留90分钟',allow_suggestions=True))
    assert searched==['开元寺',street]
    assert result.days[0].items[1].kind=='visit' and result.days[0].items[1].place_id is not None
    assert result.days[0].items[2].kind=='meal' and result.days[0].items[2].place_id is None


def test_evidence_correction_can_revise_only_ai_proposals_with_same_dates_budget_and_explicit_items():
    original=plan();repaired=deepcopy(original)
    repaired.days[0].items[1].name='中山路'
    assert validate_repair(original,repaired)==repaired
    repaired.days[0].items[0].duration_minutes=60
    with pytest.raises(ValueError):validate_repair(original,repaired)
    repaired=deepcopy(original);repaired.schedule_constraints.transport_mode='driving'
    with pytest.raises(ValueError):validate_repair(original,repaired)
    repaired=deepcopy(original);repaired.days[0].items=[]
    with pytest.raises(ValueError):validate_repair(original,repaired)


@pytest.mark.parametrize('user_named', [False, True])
def test_initial_preview_repairs_unverified_ai_stop_without_replacing_user_choice(monkeypatch, user_named):
    from app.assistant_capabilities import CapabilityDecision
    from app.assistant_context import ContextEnvelope
    from app.assistant_memory import apply_memory, literal_conditions
    from app.conversation_candidate import repair, service
    from app.planning_continuation import PreviewNeedsInput

    message = '帮我规划潮州玩一天的行程，十二月一号出发'
    if user_named:
        message += '，要去韩山师范学院'
    today = date(2026, 11, 10)
    envelope, _, _ = apply_memory(ContextEnvelope(), [], message, 'create', literal_conditions(message), today=today)
    value = DraftPlan.model_validate({'schema_version': 2, 'schedule_constraints': {
        'start_date': '2026-12-01', 'daily_start_time': '09:00', 'daily_end_time': '18:00', 'transport_mode': 'walk'},
        'days': [{'day_index': 1, 'title': '潮州', 'items': [{'item_ref': 'visit', 'kind': 'visit',
            'name': '韩山师范学院', 'duration_minutes': 90, 'selection_origin': 'assistant_proposal'}]}]})
    decision = CapabilityDecision(intent='create', city='潮州', reason_code='explicit_write', authorization_quote=message,
        candidate_command={'action': 'generate', 'source_quote': message, 'plan': value.model_dump(mode='json')})
    now = datetime.now(UTC)
    verified = Place(ref={'place_id': uuid4(), 'external_ref': {'provider_place_id': 'bridge'}},
        name='广济桥', city='潮州市', category='attraction', location={'longitude': 116.66, 'latitude': 23.66},
        source={'source_url': 'https://fixture.invalid', 'fetched_at': now, 'expires_at': now + timedelta(hours=1)})

    class Places:
        async def search(self, query):
            if query.query == verified.name:
                return SearchResponse(status='ok', items=[verified], total=1, page=1, page_size=12)
            return SearchResponse(status='empty', items=[], total=0, page=1, page_size=12)

        async def get_place(self, place_id, **kwargs):
            assert place_id == verified.ref.place_id
            return verified

    attempts = []

    async def correct(original, prepared, source):
        assert any('韩山师范学院' in blocker for blocker in prepared.coverage.blockers)
        attempts.append(source)
        corrected = original.model_copy(deep=True)
        corrected.days[0].items[0].name = verified.name
        return repair.validate_repair(original, corrected, source)

    monkeypatch.setattr(repair, 'repair_proposals', correct)
    pending = service.build_candidate(decision.candidate_command, decision, message, [], envelope,
        SimpleNamespace(service=Places()), None, today=today)
    if user_named:
        with pytest.raises(PreviewNeedsInput, match='韩山师范学院'):
            asyncio.run(pending)
        assert not attempts
    else:
        revised, prepared = asyncio.run(pending)
        assert attempts == [message]
        assert not prepared.coverage.blockers
        assert revised.plan.days[0].items[0].place_id == verified.ref.place_id


def test_long_default_walk_does_not_silently_remove_a_stop():
    original=plan();original.days[0].items[1].kind='visit'
    prepared=SimpleNamespace(city='泉州',activities=[],coverage=SimpleNamespace(blockers=[]),
        routes=[SimpleNamespace(from_ref='temple',to_ref='food',route=SimpleNamespace(duration_seconds=5400))])
    assert proposal_to_remove(original,prepared,'帮我规划泉州一天',default_walk=True) is None
    assert proposal_to_remove(original,prepared,'想去西街',default_walk=True) is None
    assert proposal_to_remove(original,prepared,'推荐2个地点',default_walk=True) is None
    assert proposal_to_remove(original,prepared,'帮我规划泉州一天',default_walk=False) is None
    original.days[0].items=original.days[0].items[1:]
    assert proposal_to_remove(original,prepared,'帮我规划泉州一天',default_walk=True) is None


@pytest.mark.parametrize('case',['optional','explicit','named','count','all_unknown','other_day','two_visits'])
def test_unverified_ai_pick_does_not_block_other_verified_visits_or_erase_user_scope(case):
    original=plan();original.days[0].items[1].kind='visit'
    if case != 'two_visits':
        original.days[0].items.append(original.days[0].items[0].model_copy(update={
            'item_ref':'museum', 'name':'博物馆', 'selection_origin':'assistant_proposal'}))
    source='请规划泉州一天'
    if case=='explicit':original.days[0].items[1].selection_origin='user_explicit'
    if case=='named':source+='，必须去西街'
    if case=='count':source+='，推荐2个地点'
    if case=='other_day':
        verified=[item for item in original.days[0].items if item.item_ref in {'temple','museum'}]
        original.days[0].items=[item for item in original.days[0].items if item.item_ref not in {'temple','museum'}]
        original.days.append(original.days[0].model_copy(update={'day_index':2,'items':verified}))
    prepared=SimpleNamespace(city='泉州',routes=[],coverage=SimpleNamespace(blockers=[]),activities=[
        SimpleNamespace(ref='temple',place=None if case=='all_unknown' else SimpleNamespace(aliases=[])),
        SimpleNamespace(ref='museum',place=None if case=='all_unknown' else SimpleNamespace(aliases=[])),
        SimpleNamespace(ref='food',place=None)])
    assert proposal_to_remove(original,prepared,source,default_walk=False)==('food' if case=='optional' else None)


def test_chat_handoff_keeps_real_candidate_status_without_repeating_the_full_timeline():
    from app.conversation_candidate.presentation import candidate_reply
    view={'city':'成都','start_date':'2026-10-27','end_date':'2026-10-29',
        'stops':[{'name':'具体地点'}]*6,'blockers':['地点还未核实'],'change_summary':[], 'stage':'needs_input',
        'summary':'09:00去具体地点，留120分钟。完整逐日活动已在卡片。'}
    text=candidate_reply(view)
    assert '成都3天' in text and '6个地点' in text and '暂不能保存' in text
    assert '09:00' not in text and '已经规划完成' not in text
    view['blockers']=[];view['stage']='ready';view['change_summary']=['首日第一项：120 → 105分钟']
    text=candidate_reply(view)
    assert '尚未保存' in text and '120 → 105分钟' in text
