"""Scoped time changes through the real candidate/preparation path; fixture POIs."""
import asyncio
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.assistant_capabilities import CapabilityDecision
from app.assistant_context import ContextEnvelope
from app.conversation_candidate import service
from app.conversation_candidate.window_edit import requested_windows, window_requests
from app.drafts.contracts import Draft, DraftPlan
from app.place_content.contracts import Place
from app.planning_continuation import candidate_adjustment_requested, remember_candidate_adjustment


def example():
    now = datetime.now(UTC)
    places = [Place(ref={'place_id': uuid4(), 'external_ref': {'provider_place_id': f'window-{i}'}},
        name=f'测试景点{i}', city='杭州', category='attraction', location={'longitude':120, 'latitude':30},
        source={'source_url':'https://fixture.invalid/place', 'fetched_at':now, 'expires_at':now+timedelta(hours=1)})
        for i in (1, 2)]
    source = '请规划杭州两天，每天9点到18点活动'
    plan = DraftPlan.model_validate({'schema_version':2, 'schedule_constraints':{
        'start_date':'2026-12-01', 'daily_start_time':'09:00', 'daily_end_time':'18:00', 'transport_mode':'walk'},
        'days':[{'day_index':i+1, 'title':'观光', 'items':[{'item_ref':f'visit{i}', 'kind':'visit', 'name':p.name,
            'place_id':p.ref.place_id, 'provider_place_id':p.ref.external_ref.provider_place_id,
            'identity_status':'provider_confirmed', 'selection_origin':'assistant_proposal',
            'duration_source':'planning_allocation', 'duration_minutes':60, 'source_quote':source}]} for i,p in enumerate(places)]})
    draft = Draft(id=uuid4(), city='杭州', title='候选', day_count=2, schema_version=2, plan=plan,
        version=1, status='active', saved=False, requirements=source, runs=[], updated_at=now)
    class Provider:
        async def get_place(self, place_id, **kwargs):
            return next(p for p in places if p.ref.place_id == place_id)
    return draft, Provider(), source


@pytest.mark.parametrize('message,start,end', [
    ('只把第二天改为10点出发、17点结束，第一天不变', time(10), time(17)),
    ('第二天上午十点出发，下午五点结束', time(10), time(17)),
    ('把第二天的游玩时间改成10:30到17:30', time(10,30), time(17,30)),
    ('第二天10点到17点活动', time(10), time(17)),
    ('第二天改为10点到17点', time(10), time(17)),
    ('第二天出发时间改为10点', time(10), time(18)),
    ('第二天结束时间改为17点', time(9), time(17)),
    ('第二天10点出发，第一天保持原样', time(10), time(18)),
    ('第二天改成11点开始、17点结束，第二天的地点和顺序不变，第一天全部不变。请给我修改后的候选，先别保存。', time(11), time(17)),
])
def test_explicit_day_boundary_and_single_edge(message, start, end):
    old, _, _ = example()
    windows, only = requested_windows(old.plan, message)
    assert only and windows == {2:{'start_time':start, 'end_time':end}}
    assert candidate_adjustment_requested(message)


@pytest.mark.parametrize('message', [
    '如果第二天10点出发，下午5点结束', '第二天不要改成10点出发',
    '朋友说第二天10点出发', '“第二天10点出发”', '第二天10点出发合适吗？',
    '第二天博物馆10点开放，17点闭馆', '第二天预约10点到17点参观博物馆',
    '第二天10点前出发', '第二天17点后结束', '第二天参观博物馆，10点出发',
    '第二天10点出发，不要修改', '第二天10点出发，或者11点出发',
    '第二天10点出发，是否合适？',
])
def test_other_clock_roles_do_not_supply_boundaries(message):
    assert window_requests(message)[0] == []


@pytest.mark.parametrize('ending', ['先别修改','先别调整','先别保存并修改','先别'])
def test_non_saving_exception_does_not_ignore_actual_pauses(ending):
    assert not candidate_adjustment_requested('第二天改成11点开始。' + ending)


def test_live_window_wording_preserves_all_stops_and_other_day():
    async def scenario():
        old, provider, source = example()
        message = '第二天改成11点开始、17点结束，第二天的地点和顺序不变，第一天全部不变。请给我修改后的候选，先别保存。'
        revised, prepared = await change(old,provider,[{'user':source}],message)
        assert revised.plan.days[0] == old.plan.days[0]
        assert [i.model_dump(exclude={'source_quote'}) for i in revised.plan.days[1].items] == [i.model_dump(exclude={'source_quote'}) for i in old.plan.days[1].items]
        assert (revised.plan.days[1].start_time,revised.plan.days[1].end_time) == (time(11),time(17))
        assert not prepared.coverage.blockers
    asyncio.run(scenario())


@pytest.mark.parametrize('message', ['第三天10点出发', '第二天19点出发', '第二天10点出发，第二天11点出发',
    '第二天10点出发，第二天不变', '每天10点出发，第一天不变'])
def test_invalid_or_conflicting_boundary_is_not_silently_dropped(message):
    old, _, _ = example()
    with pytest.raises(ValueError):
        requested_windows(old.plan, message)


async def change(old, provider, history, message, *, base=None):
    envelope = remember_candidate_adjustment(ContextEnvelope(topic_id='windows'), old, message, uuid4())
    proposed = old.plan.model_copy(deep=True)
    # Deliberately wrong model projection: the source-scoped server frame wins.
    proposed.days[0].items[0].name = '不应加入的地点'
    proposed.days[1].start_time, proposed.days[1].end_time = time(8), time(22)
    decision = CapabilityDecision(intent='create', city='杭州', reason_code='explicit_write',
        authorization_quote=message, candidate_command={'action':'generate', 'source_quote':message,
        'plan':proposed.model_dump(mode='json')})
    return await service.build_candidate(decision.candidate_command, decision, message, history,
        envelope, SimpleNamespace(service=provider), old, today=date(2026,11,7), base_presentation=base)


def test_continuous_edits_keep_other_days_and_retain_new_boundaries():
    from app.conversation_candidate.presentation import candidate_presentation
    async def scenario():
        old, provider, source = example()
        first = '第二天10点出发，17点结束，第一天不变'
        revised, prepared = await change(old, provider, [{'user':source}], first)
        assert not prepared.coverage.blockers
        assert revised.version == old.version+1 and revised.plan.days[0] == old.plan.days[0]
        assert (revised.plan.days[1].start_time, revised.plan.days[1].end_time) == (time(10),time(17))
        assert [a.planned_start_time for a in prepared.activities] == [time(9),time(10)]
        assert prepared.change_summary == ['第2天可用时间改为10:00—17:00']
        second, next_prepared = await change(revised, provider, [{'user':source},{'user':first}],
            '第二天结束时间改为16点，第一天不变', base=candidate_presentation(prepared))
        assert second.version == old.version+2 and not next_prepared.coverage.blockers
        assert second.plan.days[0] == old.plan.days[0]
        assert (second.plan.days[1].start_time,second.plan.days[1].end_time) == (time(10),time(16))
        assert next_prepared.change_summary == ['第2天可用时间改为10:00—16:00']
        # A later unrelated edit does not require the user to repeat the clocks.
        result = await service.resolve_plan(second.plan, '杭州', SimpleNamespace(service=provider),
            [{'user':source}], '重新核实当前地点', trusted_plan=second.plan, allow_suggestions=True)
        assert (result.days[1].start_time,result.days[1].end_time) == (time(10),time(16))
        assert old.plan.days[1].start_time is None
    asyncio.run(scenario())


def test_shorter_window_keeps_stops_and_exposes_blocker(monkeypatch):
    from app.conversation_candidate import repair
    def forbidden(*args, **kwargs):
        raise AssertionError('time-only changes cannot delegate stop replacement or removal')
    monkeypatch.setattr(repair, 'proposal_to_remove', forbidden)
    monkeypatch.setattr(repair, 'repair_proposals', forbidden)
    async def scenario():
        old, provider, source = example()
        revised, prepared = await change(old, provider, [{'user':source}], '第二天的游玩时间改为10点到10点半')
        assert [i.name for i in revised.plan.days[1].items] == [i.name for i in old.plan.days[1].items]
        assert any('超出每日可用时间' in value for value in prepared.coverage.blockers)
    asyncio.run(scenario())


@pytest.mark.parametrize(('message', 'old_start', 'expected', 'blocked'), [
    ('第二天出发时间改为10点，第一天不变', time(11), time(12), False),
    ('第二天出发时间改为11点半，其他午餐不变，第一天不变', time(12), time(12), True),
])
def test_time_edit_preserves_displayed_breaks_in_protected_scope(message, old_start, expected, blocked):
    from app.draft_promotion.contracts import PreviewRequest
    from app.conversation_candidate.presentation import candidate_presentation
    from app.drafts.contracts import DraftItem

    async def scenario():
        old, provider, source = example()
        quote = '每天中午留一小时吃饭'
        for day in old.plan.days:
            day.items.append(DraftItem(item_ref=f'lunch{day.day_index}', kind='meal', name='午餐',
                duration_minutes=60, duration_source='user_explicit', source_quote=quote))
        original = await service.prepare(old, PreviewRequest(expected_version=old.version,
            start_date=old.plan.schedule_constraints.start_date), provider,
            preserved_starts={'lunch1':old_start, 'lunch2':old_start})
        _, revised = await change(old, provider, [{'user':source + '，' + quote}], message,
            base=candidate_presentation(original))
        assert [window.start_time for window in revised.windows] == [old_start, expected]
        assert bool(revised.coverage.blockers) == blocked
    asyncio.run(scenario())


def test_venue_interval_cannot_become_an_unrelated_day_override():
    async def scenario():
        old, provider, source = example()
        proposed = old.plan.model_copy(deep=True)
        proposed.days[1].start_time, proposed.days[1].end_time = time(10),time(17)
        resolved = await service.resolve_plan(proposed, '杭州', SimpleNamespace(service=provider),
            [{'user':source}], '第一天博物馆10点开放17点闭馆', trusted_plan=old.plan, allow_suggestions=True)
        assert resolved.days[1].start_time is None and resolved.days[1].end_time is None
    asyncio.run(scenario())


def test_scoped_edit_preserves_an_adapted_free_window_on_the_other_day():
    from app.conversation_candidate.presentation import candidate_presentation
    from app.draft_promotion.contracts import PreviewRequest
    from app.drafts.contracts import DraftItem

    async def scenario():
        old, provider, source = example()
        first = old.plan.days[0]
        first.items[0].duration_minutes = 530
        first.items.append(DraftItem(item_ref='free', kind='free_window', name='自由活动',
            duration_minutes=30, start_time=time(17, 30), end_time=time(18), source_quote=source))
        before = await service.prepare(old, PreviewRequest(expected_version=old.version,
            start_date=old.plan.schedule_constraints.start_date), provider)
        assert not before.coverage.blockers
        assert (before.windows[0].start_time, before.windows[0].end_time) == (time(17, 50), time(18))
        _, after = await change(old, provider, [{'user': source}], '第二天出发时间改为10点，第一天不变',
            base=candidate_presentation(before))
        assert not after.coverage.blockers
        assert after.windows == before.windows
    asyncio.run(scenario())
