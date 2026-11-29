"""Source-scoped timing through candidate resolution and preparation."""
import asyncio
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.conversation_candidate.service import resolve_plan
from app.draft_promotion.contracts import PreviewRequest
from app.draft_promotion.preparation import prepare
from app.drafts.contracts import Draft, DraftItem, DraftPlan
from app.place_content.contracts import Place


FIRST_DAY = date(2026, 12, 2)
SECOND_DAY = date(2026, 12, 3)
HANGZHOU = ("浙江省博物馆孤山馆区", "花港观鱼")
NANJING = ("南京博物院", "玄武湖景区")
HANGZHOU_REQUEST = (
    "好，请把这两站排成杭州两日行程。12月2日到3日，一个人，打车，总预算600元。"
    "第一天下午只去浙江省博物馆孤山馆区，第二天下午只去花港观鱼，两处都停留两小时。"
    "先给我看行程。"
)
HANGZHOU_CLOCKS = (
    "两站的时间我想说清楚。12月2日14:00到16:00去浙江省博物馆孤山馆区，"
    "12月3日14:00到16:00去花港观鱼。每天12:00到13:00留给午饭，其他景点先不加，请给我看看这样排的行程。"
)


class Places:
    def __init__(self, city, names):
        now = datetime.now(UTC)
        self.by_name = {
            name: Place(
                ref={"place_id": uuid4(), "external_ref": {"provider_place_id": f"test-stop-{index}"}},
                city=city,
                name=name,
                category="attraction",
                location={"longitude": 119 + index / 10, "latitude": 30},
                source={"source_url": "https://fixture.invalid", "fetched_at": now,
                        "expires_at": now + timedelta(hours=1)},
            )
            for index, name in enumerate(names)
        }
        self.by_id = {place.ref.place_id: place for place in self.by_name.values()}

    async def search(self, query):
        return SimpleNamespace(items=[self.by_name[query.query]])

    async def get_place(self, place_id, **kwargs):
        return self.by_id[place_id]


def proposed_plan(*day_items):
    return DraftPlan.model_validate({
        "schema_version": 2,
        "schedule_constraints": {
            "start_date": FIRST_DAY,
            "daily_start_time": "09:00",
            "daily_end_time": "18:00",
            "transport_mode": "driving",
        },
        "days": [
            {"day_index": index, "title": f"第{index}天", "items": items}
            for index, items in enumerate(day_items, 1)
        ],
    })


def timed_visit(ref, name, quote, minutes, *, start=None, end=None):
    return DraftItem(item_ref=ref, name=name, source_quote=quote, duration_minutes=minutes,
                     duration_source="user_explicit", start_time=start, end_time=end)


async def schedule(plan, city, places, message):
    resolved = await resolve_plan(plan, city, SimpleNamespace(service=places), [], message, allow_suggestions=True)
    draft = Draft(id=uuid4(), city=city, title=f"{city}两日", day_count=2, schema_version=2,
                  plan=resolved, version=1, status="active", saved=False, requirements=message,
                  runs=[], updated_at=datetime.now(UTC))
    return await prepare(draft, PreviewRequest(expected_version=1, start_date=FIRST_DAY), places)


@pytest.mark.parametrize(("city", "names", "message", "quantity_quote", "minutes"), [
    ("杭州", HANGZHOU, HANGZHOU_REQUEST, "两处都停留两小时", 120),
    ("南京", NANJING, "请规划南京两天。第一天参观南京博物院，第二天去玄武湖景区，两个地方各停留90分钟。",
     "两个地方各停留90分钟", 90),
], ids=["hangzhou-two-stops", "nanjing-per-venue"])
def test_named_visits_share_one_authoritative_duration(city, names, message, quantity_quote, minutes):
    # One model item only cites a quantity. The other cites an entity but
    # proposes a different duration. Both need the same server-owned binding.
    plan = proposed_plan(
        [timed_visit("first", names[0], quantity_quote, minutes)],
        [timed_visit("second", names[1], names[1], minutes + 30)],
    )
    places = Places(city, names)
    prepared = asyncio.run(schedule(plan, city, places, message))
    assert not prepared.coverage.blockers
    assert [(a.name, a.day_date, a.duration_minutes, a.duration_source) for a in prepared.activities] == [
        (names[0], FIRST_DAY, minutes, "user_explicit"),
        (names[1], SECOND_DAY, minutes, "user_explicit"),
    ]
    assert [a.place_id for a in prepared.activities] == [places.by_name[name].ref.place_id for name in names]
    assert all(quantity_quote in a.source_quote and a.source_quote in message for a in prepared.activities)


@pytest.mark.parametrize("omit_second_meal", [False, True], ids=["wrong-source", "missing-day-two"])
def test_daily_meal_source_binds_even_with_wrong_or_missing_model_rows(omit_second_meal):
    places = Places("杭州", HANGZHOU)
    first = "12月2日14:00到16:00去浙江省博物馆孤山馆区"
    second = "12月3日14:00到16:00去花港观鱼"
    first_visit = timed_visit("first", HANGZHOU[0], first, 120, start=time(14), end=time(16))
    second_visit = timed_visit("second", HANGZHOU[1], second, 120, start=time(14), end=time(16))

    def meal(ref, kind, quote):
        return DraftItem(item_ref=ref, kind=kind, name="午餐", source_quote=quote, duration_minutes=45,
                         duration_source="user_explicit", start_time=time(11), end_time=time(11, 45))

    plan = proposed_plan(
        [meal("meal-first", "free_window", first), first_visit],
        [second_visit] if omit_second_meal else [meal("meal-second", "meal", "12:00到13:00"), second_visit],
    )
    prepared = asyncio.run(schedule(plan, "杭州", places, HANGZHOU_CLOCKS))
    assert not prepared.coverage.blockers
    assert [(w.day_date, w.kind, w.start_time, w.end_time, w.duration_source) for w in prepared.windows] == [
        (FIRST_DAY, "meal", time(12), time(13), "user_explicit"),
        (SECOND_DAY, "meal", time(12), time(13), "user_explicit"),
    ]
    assert all(
        w.place_id is None and "每天12:00到13:00留给午饭" in w.source_quote and w.source_quote in HANGZHOU_CLOCKS
        for w in prepared.windows
    )
    assert [(a.day_date, a.planned_start_time, a.end_time) for a in prepared.activities] == [
        (FIRST_DAY, time(14), time(16)),
        (SECOND_DAY, time(14), time(16)),
    ]


def test_meal_source_cannot_cross_a_day_specific_boundary():
    first = "12月2日12:00到13:00留给午饭"
    message = f"第一天去{HANGZHOU[0]}，第二天去{HANGZHOU[1]}。{first}。"
    meal = DraftItem(item_ref="meal", kind="meal", name="午餐", duration_minutes=60, start_time=time(12),
                     end_time=time(13), duration_source="user_explicit", source_quote="12:00到13:00留给午饭")
    plan = proposed_plan(
        [DraftItem(item_ref="first", name=HANGZHOU[0], duration_minutes=90)],
        [meal, DraftItem(item_ref="second", name=HANGZHOU[1], duration_minutes=90)],
    )
    with pytest.raises(ValueError, match="窗口.*用户原话"):
        asyncio.run(resolve_plan(plan, "杭州", SimpleNamespace(service=Places("杭州", HANGZHOU)),
                                 [], message, allow_suggestions=True))


@pytest.mark.parametrize(("quantity_clause", "quote"), [
    ("三处都停留两小时", "三处都停留两小时"),
    ("如果两处都停留两小时会怎样？", "两处都停留两小时"),
], ids=["wrong-cardinality", "hypothetical"])
def test_unbound_shared_quantity_cannot_supply_explicit_dwell_time(quantity_clause, quote):
    message = f"第一天去{HANGZHOU[0]}，第二天去{HANGZHOU[1]}，{quantity_clause}。"
    plan = proposed_plan(
        [timed_visit("first", HANGZHOU[0], quote, 120)],
        [timed_visit("second", HANGZHOU[1], quote, 120)],
    )
    with pytest.raises(ValueError, match="时长"):
        asyncio.run(resolve_plan(plan, "杭州", SimpleNamespace(service=Places("杭州", HANGZHOU)),
                                 [], message, allow_suggestions=True))


def test_shared_timing_never_authorizes_an_unselected_venue():
    plan = proposed_plan(
        [DraftItem(item_ref="first", name=HANGZHOU[0], duration_minutes=120)],
        [DraftItem(item_ref="second", name=HANGZHOU[1], duration_minutes=120),
         DraftItem(item_ref="extra", name="雷峰塔", duration_minutes=120,
                   source_quote="两处都停留两小时", selection_origin="assistant_proposal")],
    )
    with pytest.raises(ValueError, match="尚未获得提出新地点候选"):
        asyncio.run(resolve_plan(plan, "杭州", SimpleNamespace(service=Places("杭州", HANGZHOU)),
                                 [], HANGZHOU_REQUEST, allow_suggestions=False))


def test_ordinal_visit_scope_crosses_a_sentence_boundary_but_not_days():
    places = Places("南京", NANJING)
    message = (f"安排南京两日。第一天下午只安排{NANJING[0]}，第二天下午只安排{NANJING[1]}。"
               "两站各逛90分钟，每天12:00至13:00留给午饭。")
    visits = [timed_visit(f"visit-{index}", name, "两站各逛90分钟", 90)
              for index, name in enumerate(NANJING)]
    ready = asyncio.run(schedule(proposed_plan([visits[0]], [visits[1]]), "南京", places, message))
    assert not ready.coverage.blockers
    assert [(stop.planned_start_time, stop.duration_minutes) for stop in ready.activities] == [
        (time(13), 90), (time(13), 90),
    ]
    assert [(window.day_date, window.start_time, window.end_time) for window in ready.windows] == [
        (FIRST_DAY, time(12), time(13)),
        (SECOND_DAY, time(12), time(13)),
    ]
    with pytest.raises(ValueError, match="景点所在日期"):
        asyncio.run(schedule(proposed_plan([visits[1]], [visits[0]]), "南京", places, message))


def test_lunch_range_is_not_daily_availability():
    from app.conversation_candidate.schedule_evidence import trip_window

    assert trip_window(HANGZHOU_CLOCKS) is None
    assert trip_window(HANGZHOU_CLOCKS + "每天的游玩时间从10:00到18:00。")[0] == ((10, 0), (18, 0))


def test_shortening_an_exact_visit_keeps_the_start_and_other_items():
    from app.conversation_candidate.commands import apply_patches
    from app.conversation_candidate.local_edits import compile_local_edits

    first = timed_visit("first", HANGZHOU[0], "12月2日14:00到16:00去浙江省博物馆孤山馆区",
                        120, start=time(14), end=time(16))
    second = timed_visit("second", "杭州西湖风景名胜区-花港观鱼", "12月3日14:00到16:00去花港观鱼",
                         120, start=time(14), end=time(16))
    second.identity_status = "provider_confirmed"
    second.place_id = uuid4()
    meal = DraftItem(item_ref="meal", kind="meal", name="午餐", duration_minutes=60,
                     start_time=time(12), end_time=time(13))
    plan = proposed_plan([first], [meal, second])
    message = "把行程里花港观鱼的停留时间改成90分钟，其他安排照旧。先看调整后的行程。"
    command = compile_local_edits(plan, message)
    assert command is not None
    actual = apply_patches(plan, command, message)
    assert actual.days[0] == plan.days[0]
    assert actual.days[1].items[0] == plan.days[1].items[0]
    changed = actual.days[1].items[1]
    assert (changed.place_id, changed.start_time, changed.end_time, changed.duration_minutes) == (
        second.place_id, time(14), time(15, 30), 90,
    )


def test_exact_times_can_revise_an_existing_draft_without_reselecting_places():
    from app.assistant_capabilities import CapabilityDecision
    from app.assistant_context import ContextEnvelope
    from app.conversation_candidate.commands import CandidateCommand
    from app.conversation_candidate.schedule_evidence import compile_schedule_revision
    from app.conversation_candidate.service import build_candidate

    places = Places("杭州", HANGZHOU)
    old_plan = proposed_plan(*([
        DraftItem(item_ref=f"stop-{idx}", name=name, duration_minutes=120, identity_status="provider_confirmed",
                  source_quote=HANGZHOU_REQUEST, place_id=places.by_name[name].ref.place_id,
                  provider_place_id=places.by_name[name].ref.external_ref.provider_place_id),
        DraftItem(item_ref=f"meal-{idx}", kind="meal", name="午餐", duration_minutes=60,
                  selection_origin="assistant_proposal", start_time=time(15), end_time=time(16))
    ] for idx, name in enumerate(HANGZHOU)))
    old = Draft(id=uuid4(), city="杭州", title="杭州两日", day_count=2, schema_version=2,
                plan=old_plan, version=1, status="active", saved=False, requirements=HANGZHOU_REQUEST,
                runs=[], updated_at=datetime.now(UTC))
    assert compile_schedule_revision(old_plan, HANGZHOU_CLOCKS + "预算改成300元。") is None
    schedule_edit = compile_schedule_revision(old_plan, HANGZHOU_CLOCKS)
    assert schedule_edit is not None
    command = CandidateCommand(action="generate", source_quote=schedule_edit.authorization,
                               plan=schedule_edit.plan.model_dump(mode="json"))
    decision = CapabilityDecision(intent="create", reason_code="explicit_write", candidate_command=command)
    changed, prepared = asyncio.run(build_candidate(
        command, decision, HANGZHOU_CLOCKS, [{"user": HANGZHOU_REQUEST}], ContextEnvelope(),
        SimpleNamespace(service=places), old, today=date(2026, 11, 18),
        base_presentation={"draft_id": str(old.id), "draft_version": old.version}, schedule_revision=schedule_edit,
    ))
    assert (changed.id, changed.version, old.version) == (old.id, 2, 1)
    assert changed.plan.schedule_constraints == old_plan.schedule_constraints
    assert not prepared.coverage.blockers
    assert [(p.place_id, p.planned_start_time, p.end_time) for p in prepared.activities] == [
        (places.by_name[name].ref.place_id, time(14), time(16)) for name in HANGZHOU
    ]
    assert len(prepared.windows) == 2
    assert [window.ref for window in prepared.windows] == ["meal-0", "meal-1"]
    assert all((window.start_time, window.end_time) == (time(12), time(13)) for window in prepared.windows)


def test_out_of_bounds_meal_is_removed_only_when_the_assistant_proposed_it():
    from app.conversation_candidate.repair import optional_break_to_remove

    proposed_dinner = DraftItem(item_ref="dinner", kind="meal", name="晚餐", duration_minutes=60,
                                start_time=time(17, 30), end_time=time(18, 30),
                                selection_origin="assistant_proposal")
    plan = proposed_plan([DraftItem(item_ref="first", name=HANGZHOU[0], duration_minutes=120),
                          proposed_dinner],
                         [DraftItem(item_ref="second", name=HANGZHOU[1], duration_minutes=120)])
    places = Places("杭州", HANGZHOU)
    prepared = asyncio.run(schedule(plan, "杭州", places, HANGZHOU_REQUEST))
    assert any("晚餐" in blocker for blocker in prepared.coverage.blockers)
    assert optional_break_to_remove(plan, prepared, HANGZHOU_REQUEST) == "dinner"
    assert optional_break_to_remove(
        plan, prepared, HANGZHOU_REQUEST + "第一天晚饭请预留一个小时。",
    ) is None
    plan.days[0].items[1].selection_origin = "user_explicit"
    assert optional_break_to_remove(plan, prepared, HANGZHOU_REQUEST) is None


def test_filler_never_becomes_a_user_owned_window():
    places = Places("杭州", HANGZHOU)
    first_clause = "第一天下午只去浙江省博物馆孤山馆区"
    unclaimed = DraftItem(item_ref="filler", kind="free_window", name="上午自由活动", duration_minutes=180,
                          start_time=time(9), end_time=time(12), source_quote=first_clause)
    plan = proposed_plan([unclaimed, DraftItem(item_ref="first", name=HANGZHOU[0], duration_minutes=60)],
                         [DraftItem(item_ref="second", name=HANGZHOU[1], duration_minutes=60)])
    prepared = asyncio.run(schedule(plan, "杭州", places, HANGZHOU_REQUEST))
    assert not prepared.coverage.blockers
    assert not prepared.windows
    assert [visit.duration_minutes for visit in prepared.activities] == [120, 120]
