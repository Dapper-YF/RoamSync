"""Delete an account's test travel data within the auth request transaction."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AssistantSession, PlanningRun, SavedIntention, Trip
from app.community.models import CommunityBookmark, CommunityImport
from app.community.media import expire_account_uploads
from app.community.retention import retire_account_community
from app.draft_promotion.repository import prepared_plans, promotions
from app.drafts.repository import drafts
from app.place_content.repository import favorites
from app.travel_preferences.service import preferences


async def clear_account_data(db: AsyncSession, account_id: UUID) -> None:
    await retire_account_community(db, account_id)
    await expire_account_uploads(db, account_id)
    owner = str(account_id)
    await db.execute(select(AssistantSession.id).where(
        AssistantSession.owner_id == account_id).order_by(AssistantSession.id).with_for_update())
    trips = (await db.scalars(select(Trip.id).where(
        Trip.owner_id == account_id).order_by(Trip.id).with_for_update())).all()
    runs = (await db.execute(select(PlanningRun.id, PlanningRun.status).where(
        PlanningRun.trip_id.in_(trips)).order_by(PlanningRun.id).with_for_update())).all()
    if any(status in {"queued", "researching", "planning", "validating"} for _, status in runs):
        raise HTTPException(409, detail={"code": "planning_in_progress", "message": "请先停止正在生成的行程，再清空测试数据。"})

    # The public Windows profile keeps its checkpoint tables in the same
    # dedicated database. Clear all claim attempts for each deleted run.
    run_ids = [str(identity) for identity, _ in runs]
    if run_ids:
        for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
            if await db.scalar(text("SELECT to_regclass(:table)"), {"table": table}) is not None:
                await db.execute(text(
                    f"DELETE FROM {table} WHERE split_part(thread_id, ':', 1) = ANY(:runs)"
                ), {"runs": run_ids})
    await db.execute(delete(SavedIntention).where(SavedIntention.owner_id == account_id))
    await db.execute(delete(AssistantSession).where(AssistantSession.owner_id == account_id))
    for table in (promotions, prepared_plans, drafts, favorites, preferences):
        await db.execute(delete(table).where(table.c.owner_id == owner))
    await db.execute(delete(CommunityBookmark).where(CommunityBookmark.owner_id == account_id))
    await db.execute(delete(CommunityImport).where(CommunityImport.owner_id == account_id))
    await db.execute(delete(Trip).where(Trip.owner_id == account_id))
