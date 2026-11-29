import asyncio
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.assistant_context import ContextEnvelope
from app.assistant_memory import apply_memory, literal_conditions, literal_destination_update
from app.assistant_places import ContentServicePlaces
from app.budget_evidence import budget_evidence
from app.conversation_candidate.commands import preview_request_source
from app.conversation_candidate.schedule_evidence import trip_window
from app.draft_promotion.contracts import PreviewRequest
from app.draft_promotion.preparation import prepare, valid_hashes
from app.drafts.contracts import Draft, DraftPlan
from app.place_content.contracts import Place, RouteResult
from test_draft_promotion import stack

FIRST='请帮我预览苏州两日行程，先不要保存。2026年11月21日至22日，我和朋友两人从上海出发，总预算2000元，每天游玩9点到17点，公交地铁结合步行。第一天拙政园、平江路；第二天留园、山塘街。每天中午留一小时吃饭休息，节奏轻松。'
FOLLOW='这个安排可以，请把它整理成可以确认保存的完整行程方案给我看，保留刚才的日期、四个景点、每天9点到17点、午餐休息、两人2000元总预算和公共交通。先给我确认。'


def test_preview_city_and_existing_total_survive_compound_followup():
    state,_,_=apply_memory(ContextEnvelope(),[],FIRST,uuid4(),literal_conditions(FIRST),today=date(2026,11,12))
    assert state.conversation_memory['slots']['city']['value']=='苏州'
    state,_,_=apply_memory(state,[],FOLLOW,uuid4(),literal_conditions(FOLLOW),today=date(2026,11,12))
    assert state.conversation_memory['slots']['city']['value']=='苏州'
    assert state.requirements.budget_fen==200000
    assert trip_window(FIRST)[0]==((9,0),(17,0))


@pytest.mark.parametrize('text',['请预览苏州两日行程','帮我规划南京三天行程','生成完整的杭州两日行程'])
def test_city_in_explicit_plan_object(text):
    assert literal_destination_update(text)


@pytest.mark.parametrize('text',['不要生成苏州两日行程','朋友说“请预览苏州两日行程”','苏州和杭州哪个适合？',
    '请保留刚才全部条件，重新生成完整的两日行程候选，暂时不要保存。','请生成完整行程','预览三天行程'])
def test_city_is_not_taken_from_negated_reported_or_compared_plan(text):
    assert literal_destination_update(text) is None


def test_plain_preview_request_is_a_working_copy_request():
    assert preview_request_source(FIRST)


def test_clock_window_does_not_make_trip_total_a_daily_budget():
    assert budget_evidence('每天9点到17点、两人2000元总预算')['basis']=='trip_total'
    assert budget_evidence('每天预算500元')['basis']=='per_day'
    assert budget_evidence('每人总预算2000元')['basis']=='per_person'


def test_rest_source_is_not_relabelled_as_an_unrequested_meal():
    from app.conversation_candidate.windows import align_window_kind
    item={'kind':'meal','name':'午餐','selection_origin':'user_explicit','source_quote':'每天中午留一小时休息',
        'duration_minutes':60,'start_time':None,'end_time':None}
    align_window_kind(item)
    assert item['kind']=='rest' and item['name']=='休息' and item['duration_minutes']==60
    venue={**item,'kind':'meal','name':'具名餐厅'}
    align_window_kind(venue)
    assert venue['kind']=='meal' and venue['name']=='具名餐厅'


@pytest.mark.parametrize('quote', [
    '取消12点到13点午休', '不用留12点到13点午休', '博物馆12:00到13:00闭馆休息',
    '9点到17点游玩并留一小时午餐', '第二天12点到13点休息', '11月22日12点到13点休息',
    '第二天，中午12点到13点休息', '11月22日，中午12点到13点休息',
    '中午12点到13点休息吗', '中午12点到13点休息？',
])
def test_unrelated_or_withdrawn_clocks_do_not_define_the_break(quote):
    from app.conversation_candidate.windows import meal_or_rest_interval

    assert meal_or_rest_interval(quote, 1, date(2026, 11, 21)) is None


@pytest.mark.parametrize('source', [
    '第2天和第3天中午12点到13点休息', '第二至第三天中午12点到13点休息',
    '第2天到第3天中午12点到13点休息', '第二天和第三天，中午12点到13点休息',
    '11月22日至23日中午12点到13点休息', '11月22日至11月23日中午12点到13点休息',
    '2026-11-22到2026-11-23中午12点到13点休息', '11月22日、11月23日，中午12点到13点休息',
])
def test_literal_break_scope_supports_explicit_dates_and_day_ranges(source):
    from app.conversation_candidate.windows import meal_or_rest_interval, scoped_break_source

    for index in range(1, 5):
        day = date(2026, 11, 20 + index)
        expected = (720, 780) if index in {2, 3} else None
        assert meal_or_rest_interval(source, index, day) == expected
        assert scoped_break_source('中午12点到13点休息', [source], index, day) == (source if expected else None)


@pytest.mark.parametrize(('text', 'quote', 'valid'), [
    ('第二天，中午12点到13点休息，第一天不留午休', '中午12点到13点休息', False),
    ('11月22日，中午12点到13点休息，其他天不要安排午休', '中午12点到13点休息', False),
    ('中午12点到13点休息吗？', '中午12点到13点休息', False),
    ('第一天，中午12点到13点休息', '中午12点到13点休息', True),
    ('16点到17点逛街，中午留一小时休息', '16点到17点逛街，中午留一小时休息', True),
])
def test_resolve_plan_uses_full_scope_and_does_not_borrow_other_activity_clocks(text, quote, valid):
    from app.conversation_candidate.service import resolve_plan

    draft, places, items = fixture()
    draft.schema_version, draft.day_count = 2, 1
    draft.plan = DraftPlan.model_validate({'schema_version':2,'schedule_constraints':{'start_date':'2026-11-21',
        'daily_start_time':'09:00','daily_end_time':'17:00','transport_mode':'walk'},'days':[{'day_index':1,'title':'休闲',
        'items':[{'item_ref':'visit','kind':'visit','name':'拙政园','duration_minutes':90,'source_quote':'去拙政园'},
            {'item_ref':'break','kind':'rest','name':'休息','start_time':'16:00','end_time':'17:00','duration_minutes':60,
                'duration_source':'user_explicit','source_quote':quote}]}]})
    history = [{'user':'','place_cards':[{'place':items[0].model_dump(mode='json') | {'place_id':str(items[0].ref.place_id)}}]}]
    operation = resolve_plan(draft.plan, '苏州', SimpleNamespace(service=places), history,
        '请生成苏州一日行程，去拙政园。' + text, allow_suggestions=True)
    if not valid:
        with pytest.raises(ValueError, match='候选窗口缺少'):
            asyncio.run(operation)
        return
    draft.plan = asyncio.run(operation)
    preview = asyncio.run(prepare(draft, PreviewRequest(expected_version=1, start_date='2026-11-21'), places))
    assert not preview.coverage.blockers
    assert (preview.windows[0].start_time, preview.windows[0].end_time) == (time(12), time(13))


@pytest.mark.parametrize(('quote', 'start', 'end', 'model_duration', 'model_source'), [
    ('每天中午留一小时休息', None, None, 60, 'user_explicit'),
    ('每天中午12点到13点休息', time(12), time(13), 60, 'user_explicit'),
    ('每天中午留一小时休息', None, None, 45, 'planning_allocation'),
    ('每天中午12点到13点休息', time(12), time(13), 45, 'planning_allocation'),
])
def test_proposed_generic_window_keeps_independently_verified_user_duration(quote, start, end, model_duration, model_source):
    from app.conversation_candidate.service import resolve_plan
    _,places,items=fixture()
    message='请生成苏州一日行程，去拙政园，'+quote
    value=DraftPlan.model_validate({'schema_version':2,'schedule_constraints':{'start_date':'2026-11-21',
        'daily_start_time':'09:00','daily_end_time':'17:00','transport_mode':'walk'},'days':[{'day_index':1,'title':'休闲',
        'items':[{'item_ref':'visit','kind':'visit','name':'拙政园','duration_minutes':90,'source_quote':'去拙政园'},
            {'item_ref':'lunch','kind':'meal','name':'午餐','duration_minutes':model_duration,'selection_origin':'assistant_proposal',
                'duration_source':model_source,'source_quote':quote}]}]})
    history=[{'user':'','place_cards':[{'place':items[0].model_dump(mode='json') | {'place_id':str(items[0].ref.place_id)}}]}]
    resolved=asyncio.run(resolve_plan(value,'苏州',SimpleNamespace(service=places),history,message,
        allow_suggestions=True,proposal_source='请生成苏州一日行程'))
    window=resolved.days[0].items[1]
    assert (window.kind,window.duration_minutes,window.source_quote)==('rest',60,quote)
    assert (window.start_time,window.end_time)==(start,end)


def fixture():
    now=datetime.now(UTC)
    names=['拙政园','平江路','留园','山塘街']
    items=[Place(ref={'place_id':uuid4(),'external_ref':{'provider_place_id':str(n)}},name=name,
        city='苏州市',category='attraction',location={'longitude':120+n*.001,'latitude':31},
        source={'source_url':'https://fixture.invalid/place','fetched_at':now,'expires_at':now+timedelta(hours=1)})
        for n,name in enumerate(names)]
    class Places:
        async def get_place(self, identity, **kwargs): return next(p for p in items if p.ref.place_id==identity)
        async def query_route(self, query):
            return RouteResult(origin=query.origin,destination=query.destination,mode=query.mode,
                distance_meters=800,duration_seconds=1200,walking_duration_seconds=1200,
                path=[query.origin,query.destination],source={'source_url':'https://fixture.invalid/route',
                    'fetched_at':now,'expires_at':now+timedelta(hours=1)})
    plan=DraftPlan(days=[{'day_index':n+1,'title':'慢游','items':[{'name':p.name,'place_id':p.ref.place_id,
        'identity_status':'provider_confirmed','note':'模型备注不得成为时间依据'} for p in items[n*2:n*2+2]]} for n in range(2)])
    draft=Draft(id=uuid4(),city='苏州',title='表单回归',day_count=2,requirements=FIRST,version=1,
        status='active',saved=True,plan=plan,runs=[],updated_at=now)
    return draft,Places(),items


def test_form_total_only_and_source_bound_timing_reach_hash_protected_preview():
    draft,places,_=fixture()
    request=PreviewRequest(expected_version=1,start_date='2026-11-21',total_budget_fen=200000,transport_mode='transit')
    value=asyncio.run(prepare(draft,request,places))
    assert not value.coverage.blockers
    assert value.constraints.total_budget_fen==200000 and value.constraints.daily_budget_fen==200000
    assert (value.constraints.daily_start_time,value.constraints.daily_end_time)==(time(9),time(17))
    assert [a.planned_start_time for a in value.activities]==[time(9),time(13),time(9),time(13)]
    assert [(w.start_time,w.end_time) for w in value.windows]==[(time(12),time(13))]*2
    assert valid_hashes(value)
    changed=value.model_copy(deep=True);changed.windows[0].end_time=time(13,30)
    assert not valid_hashes(changed)
    changed=value.model_copy(deep=True);changed.day_constraints[0].end_time=time(19)
    assert not valid_hashes(changed)


def test_model_notes_cannot_create_form_timing_or_lunch_authority():
    draft,places,_=fixture();draft.requirements='轻松逛逛'
    draft.plan.days[0].items[0].note='每天10点到19点，中午12点到13点午餐休息'
    value=asyncio.run(prepare(draft,PreviewRequest(expected_version=1,start_date='2026-11-21'),places))
    assert value.constraints.daily_start_time==time(9) and value.constraints.daily_end_time==time(21)
    assert value.windows==[]


@pytest.mark.parametrize('quote',['中午12点到13点吃饭休息','中午12点到13点休息'])
def test_explicit_noon_clocks_keep_the_period_evidence_when_normalized(quote):
    draft,places,_=fixture()
    draft.requirements='每天9点到17点，'+quote
    value=asyncio.run(prepare(draft,PreviewRequest(expected_version=1,start_date='2026-11-21'),places))
    assert [(w.start_time,w.end_time) for w in value.windows]==[(time(12),time(13))]*2


def test_dated_transit_revalidation_reuses_the_same_signed_departure():
    from app.draft_promotion.preparation import refresh_equivalent
    draft,places,_=fixture()
    calls=[]
    original=places.query_route
    async def route(query):
        calls.append(query.departure_at)
        return await original(query)
    places.query_route=route
    value=asyncio.run(prepare(draft,PreviewRequest(expected_version=1,start_date='2026-11-21',
        total_budget_fen=200000,transport_mode='transit'),places))
    assert len(calls)==2 and all(t and t.utcoffset()==timedelta(hours=8) for t in calls)
    assert [t.date() for t in calls]==[date(2026,11,21),date(2026,11,22)]
    before=calls[:]
    checked,error=asyncio.run(refresh_equivalent(value,places))
    assert checked['equivalent'] and error is None and calls[2:]==before
    changed=value.model_copy(deep=True)
    changed.routes[0].departure_at+=timedelta(minutes=1)
    assert not valid_hashes(changed)
    async def changed_route(query):
        result=await original(query)
        return result.model_copy(update={'duration_seconds':result.duration_seconds+60})
    places.query_route=changed_route
    checked,error=asyncio.run(refresh_equivalent(value,places))
    assert checked is None and '变化' in error


@pytest.mark.parametrize(('stop_minutes', 'morning_seconds', 'query_times', 'arrival'), [
    (165, 900, (time(11, 45),), time(13)),
    (165, 901, (time(11, 45), time(13)), time(13, 25)),
    (180, 1200, (time(13),), time(13, 25)),
])
def test_transit_route_uses_the_first_continuous_interval_outside_lunch(stop_minutes, morning_seconds, query_times, arrival):
    from app.draft_promotion.preparation import refresh_equivalent

    async def scenario():
        draft, places, _ = fixture()
        original = places.query_route
        calls = []

        async def query_route(query):
            calls.append(query.departure_at)
            route = await original(query)
            duration = 1500 if query.departure_at.time() == time(13) else morning_seconds
            return route.model_copy(update={'duration_seconds': duration, 'walking_duration_seconds': 120})

        places.query_route = query_route
        plan = await prepare(draft, PreviewRequest(expected_version=1, start_date='2026-11-21',
            transport_mode='transit', duration_minutes=stop_minutes), places)

        assert not plan.coverage.blockers
        assert valid_hashes(plan)
        assert [a.planned_start_time for a in plan.activities] == [time(9), arrival] * 2
        assert [(r.day_date, r.departure_at.time()) for r in plan.routes] == [
            (date(2026, 11, 21), query_times[-1]), (date(2026, 11, 22), query_times[-1]),
        ]
        assert [(t.date(), t.time(), t.utcoffset()) for t in calls] == [
            (day, at, timedelta(hours=8)) for day in (date(2026, 11, 21), date(2026, 11, 22)) for at in query_times
        ]
        calls.clear()
        checked, error = await refresh_equivalent(plan, places)
        assert error is None and checked['equivalent']
        assert calls == [r.departure_at for r in plan.routes]

    asyncio.run(scenario())


@pytest.mark.parametrize('mode', ['walk', 'driving'])
def test_undated_route_reuses_evidence_after_lunch_and_blocks_an_overrun(mode):
    async def scenario():
        draft, places, _ = fixture()
        draft.requirements = '每天9点到16点，中午12点到13点午餐休息。'
        places.query_route = AsyncMock(wraps=places.query_route)
        plan = await prepare(draft, PreviewRequest(expected_version=1, start_date='2026-11-21',
            transport_mode=mode, duration_minutes=165), places)

        assert [a.planned_start_time for a in plan.activities] == [time(9), time(13, 20)] * 2
        assert places.query_route.await_count == 2
        assert all(call.args[0].departure_at is None for call in places.query_route.await_args_list)
        assert all(r.departure_at is None for r in plan.routes)
        assert len(plan.coverage.blockers) == 2
        assert all('超出每日可用时间' in blocker for blocker in plan.coverage.blockers)

    asyncio.run(scenario())


def test_selected_place_discussion_reuses_only_fresh_exact_identity():
    _,_,items=fixture();place=items[0]
    service=SimpleNamespace(repository=SimpleNamespace(get=lambda _:place),get_place=AsyncMock(side_effect=TimeoutError))
    port=ContentServicePlaces(service)
    assert asyncio.run(port.get_place(place.ref.place_id)).place_id==place.ref.place_id
    service.get_place.assert_not_awaited()
    place.source.expires_at=datetime.now(UTC)-timedelta(seconds=1)
    with pytest.raises(TimeoutError):asyncio.run(port.get_place(place.ref.place_id))
    service.get_place.assert_awaited_once()


def test_form_lunch_total_only_survive_actual_postgres_confirm_and_accept(stack):
    from app.draft_promotion.contracts import ConfirmRequest
    from app.database import Activity, DayPlan, TripArrangementItem, TripPreferences
    from sqlalchemy import select
    async def scenario():
        service,repo,places,owner,draft,sessions,_=stack
        def requirements(current):
            current.requirements=f'每天9点到17点，中午12点到13点午餐休息，下午{places.items[1].name}'
        draft=repo.mutate(owner,draft.id,draft.version,requirements)
        value=await service.preview(owner,draft.id,PreviewRequest(expected_version=draft.version,
            start_date='2026-11-21',total_budget_fen=100000))
        assert not value.coverage.blockers
        request=ConfirmRequest(request_id=uuid4(),prepared_id=value.id,prepared_hash=value.prepared_hash,
            action='create_and_adopt',confirmation='创建并采用当前方案')
        operation=await service.confirm(owner,request)
        operation=await service.resume(owner,operation.id)
        assert operation.status=='applied'
        async with sessions() as db:
            activities=list((await db.scalars(select(Activity).join(DayPlan,Activity.day_plan_id==DayPlan.id).where(DayPlan.trip_id==operation.target_trip_id).order_by(Activity.scheduled_time))).all())
            windows=list((await db.scalars(select(TripArrangementItem).where(TripArrangementItem.trip_id==operation.target_trip_id))).all())
            preferences=await db.get(TripPreferences,operation.target_trip_id)
            assert [a.scheduled_time for a in activities]==[time(9),time(13)]
            assert [(w.start_time,w.end_time) for w in windows]==[(time(12),time(13))]
            assert preferences.daily_end_time==time(17)
    asyncio.run(scenario())


def test_form_adopts_a_real_route_after_lunch_on_first_confirmation(stack):
    from sqlalchemy import select

    from app.database import Activity, DayPlan, RouteLeg, TripArrangementItem
    from app.draft_promotion.contracts import ConfirmRequest

    async def scenario():
        service, repo, places, owner, draft, sessions, _ = stack

        def requirements(current):
            current.requirements = '每天9点到17点，中午12点到13点午餐休息。'

        draft = repo.mutate(owner, draft.id, draft.version, requirements)
        original = places.query_route

        async def query_route(query):
            route = await original(query)
            return route.model_copy(update={'duration_seconds': 1200, 'walking_duration_seconds': 120})

        places.query_route = AsyncMock(side_effect=query_route)
        plan = await service.preview(owner, draft.id, PreviewRequest(expected_version=draft.version,
            start_date='2026-11-21', transport_mode='transit', duration_minutes=180))
        assert not plan.coverage.blockers
        assert plan.routes[0].departure_at.isoformat() == '2026-11-21T13:00:00+08:00'
        request = ConfirmRequest(request_id=uuid4(), prepared_id=plan.id, prepared_hash=plan.prepared_hash,
            action='create_and_adopt', confirmation='创建并采用当前方案')
        operation = await service.confirm(owner, request)
        applied = await service.resume(owner, operation.id)
        assert applied.status == 'applied', applied.model_dump_json()
        assert [c.args[0].departure_at for c in places.query_route.await_args_list] == [plan.routes[0].departure_at] * 2
        assert (await service.confirm(owner, request)).target_trip_id == applied.target_trip_id

        async with sessions() as db:
            activities = (await db.scalars(select(Activity).join(DayPlan).where(
                DayPlan.trip_id == applied.target_trip_id).order_by(Activity.position))).all()
            assert [a.scheduled_time for a in activities] == [time(9), time(13, 20)]
            window = (await db.scalars(select(TripArrangementItem).where(
                TripArrangementItem.trip_id == applied.target_trip_id))).one()
            assert (window.kind, window.start_time, window.end_time) == ('free_window', time(12), time(13))
            leg = (await db.scalars(select(RouteLeg).where(RouteLeg.from_activity_id == activities[0].id))).one()
            assert (leg.to_activity_id, leg.mode, leg.duration_minutes, leg.is_estimated) == (activities[1].id, 'transit', 20, False)

    asyncio.run(scenario())
