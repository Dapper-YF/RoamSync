import asyncio

import pytest

from app.database import PlanRevision
from app.plan_revision_service import accept_plan_revision
from app.revision_presentation import revision_presentation_hash
from test_formal_write_protection import sample, pending_revision, current


def test_locked_accept_rejects_changed_content_and_does_not_write(sample):
    async def run():
        rid=await pending_revision(sample)
        before=await current(sample)
        async with sample.sessions() as db:
            revision=await db.get(PlanRevision,rid)
            shown=revision_presentation_hash(revision)
            revision.reason='显示后发生变化'
            await db.commit()
            with pytest.raises(ValueError,match='内容已经变化'):
                await accept_plan_revision(db,rid,expected_presentation_hash=shown)
            await db.rollback()
        assert await current(sample)==before
    asyncio.run(run())


def test_api_and_locked_revision_hash_are_identical(sample):
    async def run():
        from app.schemas import PlanRevisionResponse
        rid=await pending_revision(sample)
        async with sample.sessions() as db:
            revision=await db.get(PlanRevision,rid)
            view=PlanRevisionResponse.model_validate(revision)
            assert view.presentation_hash==revision_presentation_hash(revision)
            await accept_plan_revision(db,rid,expected_presentation_hash=view.presentation_hash)
            assert (await db.get(PlanRevision,rid)).status=='accepted'
    asyncio.run(run())


def test_displayed_revision_read_uses_same_snapshot_and_refuses_a_wrong_hash(sample):
    async def run():
        from app.planning_context import build_planning_context
        from app.saved_trip_reads import load_saved_trip_read,render_displayed_revision
        rid=await pending_revision(sample)
        async with sample.sessions() as db:
            revision=await db.get(PlanRevision,rid)
            revision.before_snapshot=(await build_planning_context(db,sample.trip_id)).model_dump(mode='json')
            snapshot=dict(revision.proposed_snapshot);snapshot['activities']=[dict(a) for a in snapshot['activities']]
            snapshot['activities'][0]['duration_minutes']=20
            revision.proposed_snapshot=snapshot
            await db.commit()
            ref={'id':rid,'run_id':revision.planning_run_id,'hash':revision_presentation_hash(revision)}
            before=await current(sample)
            read=await load_saved_trip_read(db,sample.trip_id,revision_ref=ref)
            assert read.displayed_revision and '30分钟 →' in render_displayed_revision(read)
            assert '20分钟' in render_displayed_revision(read)
            assert not (await load_saved_trip_read(db,sample.trip_id,revision_ref={**ref,'hash':'0'*64})).displayed_revision
            assert not (await load_saved_trip_read(db,sample.trip_id)).displayed_revision
            assert await current(sample)==before
    asyncio.run(run())


def test_content_changed_while_accept_waits_for_revision_lock_is_rejected(sample):
    from sqlalchemy import select
    from test_formal_write_protection import wait_for_blocked
    async def run():
        rid=await pending_revision(sample);before=await current(sample)
        async with sample.sessions() as guard:
            revision=await guard.scalar(select(PlanRevision).where(PlanRevision.id==rid).with_for_update())
            shown=revision_presentation_hash(revision)
            async def adopt():
                async with sample.sessions() as db:
                    with pytest.raises(ValueError,match='内容已经变化'):
                        await accept_plan_revision(db,rid,expected_presentation_hash=shown)
                    await db.rollback()
            task=asyncio.create_task(adopt())
            await wait_for_blocked(sample)
            revision.reason='锁等待期间修改了候选内容'
            await guard.commit()
            await asyncio.wait_for(task,8)
        assert await current(sample)==before
    asyncio.run(run())


async def route_adjusted_revision(sample):
    """The graph's persisted historical explanation, separate from live risks."""
    from app.schemas import PlanValidationIssue
    rid = await pending_revision(sample)
    async with sample.sessions() as db:
        revision = await db.get(PlanRevision, rid)
        candidate = revision.proposed_snapshot["activities"][0]
        changes = [{"candidate_id": candidate["candidate_id"], "day_date": candidate["day_date"],
                    "from_time": "08:50", "to_time": candidate["planned_start_time"][:5]}]
        revision.difference_summary = {**revision.difference_summary, "schedule_adjustments": changes}
        issue = PlanValidationIssue(code="route_schedule_adjusted",
            message="已根据查询到的路线时长和每日时间窗调整活动时间，预留交通时间。",
            details={"adjustments": changes})
        revision.validation_result = {"valid": True, "errors": [], "warnings": [issue.model_dump(mode="json")]}
        await db.commit()
    return rid


def test_bound_route_adjustment_explanation_survives_same_version_accept(sample):
    async def run():
        rid = await route_adjusted_revision(sample)
        before = await current(sample)
        async with sample.sessions() as db:
            revision = await db.get(PlanRevision, rid)
            shown = revision_presentation_hash(revision)
            warnings = revision.validation_result["warnings"]
            await accept_plan_revision(db, rid, expected_presentation_hash=shown)
            assert revision.status == "accepted"
            assert revision.validation_result["warnings"] == warnings
        assert (await current(sample))["version"] == before["version"] + 1
    asyncio.run(run())


@pytest.mark.parametrize("mismatch", ["candidate_id", "day_date", "to_time", "from_time", "summary", "message"])
def test_unbound_route_adjustment_explanation_cannot_bypass_review(sample, mismatch):
    from copy import deepcopy
    async def run():
        rid = await route_adjusted_revision(sample)
        before = await current(sample)
        async with sample.sessions() as db:
            revision = await db.get(PlanRevision, rid)
            summary = deepcopy(revision.difference_summary)
            validation = deepcopy(revision.validation_result)
            if mismatch == "summary":
                summary["schedule_adjustments"][0]["from_time"] = "08:40"
            elif mismatch == "message":
                validation["warnings"][0]["message"] = "其他未经核验的风险说明"
            else:
                value = {"candidate_id": "unknown", "day_date": "2026-11-08", "to_time": "09:01", "from_time": "not-a-time"}[mismatch]
                summary["schedule_adjustments"][0][mismatch] = value
                validation["warnings"][0]["details"]["adjustments"][0][mismatch] = value
            revision.difference_summary = summary
            revision.validation_result = validation
            await db.commit()
            shown = revision_presentation_hash(revision)
            with pytest.raises(ValueError, match="风险已变化"):
                await accept_plan_revision(db, rid, expected_presentation_hash=shown)
            await db.rollback()
        assert await current(sample) == before
    asyncio.run(run())


@pytest.mark.parametrize("risk_kind", ["warning", "error"])
def test_new_live_risk_still_blocks_route_adjusted_accept(sample, monkeypatch, risk_kind):
    import app.plan_revision_service as service
    from app.schemas import PlanValidationIssue
    original = service.validate_candidate_plan
    async def changed_risk(*args, **kwargs):
        result = await original(*args, **kwargs)
        issue = PlanValidationIssue(code="new_live_risk", message="采用前发现新的事实风险")
        if risk_kind == "warning":
            result.warnings.append(issue)
        else:
            result.valid = False
            result.errors.append(issue)
        return result
    monkeypatch.setattr(service, "validate_candidate_plan", changed_risk)
    async def run():
        rid = await route_adjusted_revision(sample)
        before = await current(sample)
        async with sample.sessions() as db:
            revision = await db.get(PlanRevision, rid)
            shown = revision_presentation_hash(revision)
            with pytest.raises(ValueError, match="风险已变化"):
                await accept_plan_revision(db, rid, expected_presentation_hash=shown)
            await db.rollback()
        assert await current(sample) == before
    asyncio.run(run())


def test_route_adjustment_tampered_after_display_still_fails_source_hash(sample):
    from copy import deepcopy
    async def run():
        rid = await route_adjusted_revision(sample)
        before = await current(sample)
        async with sample.sessions() as db:
            revision = await db.get(PlanRevision, rid)
            shown = revision_presentation_hash(revision)
            summary = deepcopy(revision.difference_summary)
            summary["schedule_adjustments"][0]["from_time"] = "08:40"
            revision.difference_summary = summary
            await db.commit()
            with pytest.raises(ValueError, match="内容已经变化"):
                await accept_plan_revision(db, rid, expected_presentation_hash=shown)
            await db.rollback()
        assert await current(sample) == before
    asyncio.run(run())
