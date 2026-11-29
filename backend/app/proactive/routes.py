from typing import Callable, Literal
from uuid import UUID
from datetime import UTC, datetime
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from app.database import PlanRevision, PlanningRun, Trip
from app.place_content.routes import unavailable_owner
from app.revision_presentation import revision_review, revision_presentation_hash
from app.planning_run_repository import StalePlanningRunError
from .models import ProactiveTripState, TripUpdate
from .service import (ensure_state, claim_check, run_check, prepare_update,
    accept_update, undo_update, preview_outcome, weather_date_scope)


class PolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: Literal["suggest", "low_risk_auto"]
    expected_trip_version: int = Field(ge=1)
    expected_policy_version: int = Field(ge=1)
    confirm_scope: bool = False


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_trip_version: int = Field(ge=1)
    presentation_hash: str | None = Field(default=None, min_length=64, max_length=64)


class CheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_expired: bool = False


def create_router(sessions, owner_dependency: Callable = unavailable_owner):
    router = APIRouter(prefix="/api/v1", tags=["trip-updates"])

    def owner(value=Depends(owner_dependency)):
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise HTTPException(401, "请先登录")
        return value

    async def owned(session, trip_id, update_id, user):
        await ensure_state(session, trip_id, user)
        row = await session.get(TripUpdate, update_id)
        if row is None or row.trip_id != trip_id or row.owner_id != user:
            raise HTTPException(404, "建议不存在")
        return row

    @router.get("/trips/{trip_id}/updates")
    async def listing(trip_id: UUID, pending_update_id: UUID | None = None, user: str = Depends(owner)):
        from app.travel_facts.opening_hours import opening_coverage
        async with sessions() as session:
            try:
                state = await ensure_state(session, trip_id, user)
                trip = await session.get(Trip, trip_id)
                scope = weather_date_scope(trip)
                await session.commit()
                rows = list((await session.scalars(select(TripUpdate).where(TripUpdate.trip_id == trip_id, TripUpdate.owner_id == user)
                    .order_by(TripUpdate.created_at.desc()).limit(30))).all())
                # Recovery must be able to inspect a pending command even after
                # its update has moved outside the latest 30 entries.
                if pending_update_id and all(row.id != pending_update_id for row in rows):
                    pending = await session.get(TripUpdate, pending_update_id)
                    if pending and pending.trip_id == trip_id and pending.owner_id == user:
                        rows.append(pending)
                items = []
                for row in rows:
                    run = await session.get(PlanningRun, row.planning_run_id) if row.planning_run_id else None
                    revision = await session.scalar(select(PlanRevision).where(PlanRevision.planning_run_id == run.id)
                        .order_by(PlanRevision.revision_number.desc()).limit(1)) if run else None
                    # Worker owns readiness and automatic policy. While it is
                    # reconciling, continue polling rather than racing adoption.
                    if row.status == 'planning' and run and run.status == 'awaiting_confirmation':
                        status, blocker = 'planning', None
                    else:
                        status, blocker = await preview_outcome(session, row, run, revision)
                    items.append({"id": row.id, "kind": row.kind, "status": status, "reason": row.reason,
                        "base_trip_version": row.base_trip_version, "affected": row.affected,
                        "created_at": row.created_at, "auto_blockers": list(dict.fromkeys([*row.auto_blockers, *([blocker] if blocker else [])])),
                        "evidence_expires_at": row.evidence.get("expires_at"),
                        "preference_changes": row.evidence.get("changes"), "authorization": row.authorization,
                        "accepted_trip_version": row.accepted_trip_version,
                        "run_id": row.planning_run_id, "run_status": run.status if run else None,
                        "revision_id": revision.id if revision else None,
                        "presentation_hash": revision_presentation_hash(revision) if revision else None,
                        "review": revision_review(revision) if revision else None})
                return {"policy": state.policy, "policy_version": state.policy_version, "authorized_at": state.authorized_at,
                    "last_checked_at": state.last_checked_at, "next_check_at": state.next_check_at,
                    "check_status": scope[0] if scope else state.check_status,
                    "check_message": scope[1] if scope else state.check_message, "items": items,
                    "opening_coverage": opening_coverage(),
                    "pending_lookup": {"id": pending_update_id,
                        "status": "found" if any(row.id == pending_update_id for row in rows) else "not_found"}
                        if pending_update_id else None}
            except PermissionError as exc:
                raise HTTPException(403, str(exc)) from None
            except ValueError as exc:
                raise HTTPException(404, str(exc)) from None

    @router.post("/trips/{trip_id}/updates/check")
    async def check(trip_id: UUID, tasks: BackgroundTasks, body: CheckRequest | None = None, user: str = Depends(owner)):
        try:
            claim = await claim_check(sessions, trip_id=trip_id, owner=user, refresh_expired=bool(body and body.refresh_expired))
            if claim:
                tasks.add_task(run_check, sessions, claim)
            return {"status": "checking" if claim else "not_due"}
        except (PermissionError, ValueError) as exc:
            raise HTTPException(403, str(exc)) from None

    @router.put("/trips/{trip_id}/updates/policy")
    async def policy(trip_id: UUID, body: PolicyRequest, user: str = Depends(owner)):
        from app.formal_write import lock_trip
        async with sessions() as session:
            try:
                trip = await lock_trip(session, trip_id)
                await ensure_state(session, trip_id, user)
                state = await session.scalar(select(ProactiveTripState).where(ProactiveTripState.trip_id == trip_id).with_for_update())
                if trip.version != body.expected_trip_version or state.policy_version != body.expected_policy_version:
                    raise ValueError("旅行或授权已变化，请刷新后重试")
                if body.policy == "low_risk_auto" and not body.confirm_scope:
                    raise ValueError("请明确确认此旅行的自动调整范围")
                state.policy = body.policy
                state.policy_version += 1
                state.authorized_at = datetime.now(UTC) if body.policy == "low_risk_auto" else None
                await session.commit()
                return {"policy": state.policy, "policy_version": state.policy_version}
            except PermissionError as exc:
                raise HTTPException(403, str(exc)) from None
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from None

    @router.post("/trips/{trip_id}/updates/{update_id}/{action}")
    async def decide(trip_id: UUID, update_id: UUID, action: Literal["preview", "accept", "dismiss", "undo"],
        body: DecisionRequest, user: str = Depends(owner)):
        from app.formal_write import lock_trip
        async with sessions() as session:
            try:
                row = await owned(session, trip_id, update_id, user)
                trip = await session.get(Trip, trip_id)
                if trip.version != body.expected_trip_version:
                    raise ValueError("旅行已经变化，请重新查看")
                if action == "preview":
                    run = await prepare_update(session, row)
                    return {"status": "planning", "run_id": run.id}
                if action == "accept":
                    if not body.presentation_hash:
                        raise ValueError("请先查看完整前后差异")
                    await accept_update(session, row, body.expected_trip_version, body.presentation_hash)
                elif action == "undo":
                    await undo_update(session, row, body.expected_trip_version)
                else:
                    await lock_trip(session, trip_id)
                    row = await session.scalar(select(TripUpdate).where(TripUpdate.id == update_id).with_for_update().execution_options(populate_existing=True))
                    if row.status in {"accepted", "undone"}:
                        raise ValueError("已采用的调整请使用撤销")
                    if row.planning_run_id:
                        run = await session.scalar(select(PlanningRun).where(PlanningRun.id == row.planning_run_id).with_for_update())
                        revision = await session.scalar(select(PlanRevision).where(PlanRevision.planning_run_id == run.id, PlanRevision.status == "pending").with_for_update())
                        if run.status == "accepted":
                            raise ValueError("调整已采用，请刷新后使用撤销")
                        if revision:
                            revision.status, revision.decided_at = "rejected", datetime.now(UTC)
                        run.status, run.completed_at = "rejected", datetime.now(UTC)
                        run.worker_id = run.worker_lease_expires_at = None
                    row.status, row.decided_at = "dismissed", datetime.now(UTC)
                    await session.commit()
                return {"status": action}
            except PermissionError as exc:
                raise HTTPException(403, str(exc)) from None
            except (ValueError, StalePlanningRunError) as exc:
                await session.rollback()
                raise HTTPException(409, str(exc) or "旅行已变化，请刷新后重试") from None
    return router
