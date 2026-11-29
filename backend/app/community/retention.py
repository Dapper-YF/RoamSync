"""Expire data that no longer serves moderation or account recovery."""
import asyncio
from datetime import UTC, datetime, timedelta
import logging
from uuid import UUID

from sqlalchemy import delete, exists, func, select, update

from app.database import session_factory
from .governance import member_profile
from .models import (
    CommunityAppeal, CommunityAudit, CommunityCase, CommunityNotice, CommunityPost,
    CommunityPostRevision, CommunityProfile, CommunityReport,
)

logger = logging.getLogger(__name__)
EVIDENCE_AGE = timedelta(days=90)
AUDIT_AGE = timedelta(days=180)


async def retire_account_community(db, owner: UUID):
    # Match the contribution lock order. This also serializes against new drafts.
    profile = await member_profile(db, owner, lock=True)
    profile.nickname, profile.avatar = "", 0
    post_ids = select(CommunityPost.id).where(CommunityPost.owner_id == owner)
    # State changes take the post lock before the associated case lock.
    await db.execute(post_ids.order_by(CommunityPost.id).with_for_update())
    await db.execute(update(CommunityCase).where(
        CommunityCase.post_id.in_(post_ids), CommunityCase.status == "open"
    ).values(version=CommunityCase.version + 1))
    await db.execute(delete(CommunityPostRevision).where(
        CommunityPostRevision.post_id.in_(post_ids), ~reported_revision()
    ))
    await db.execute(update(CommunityPost).where(CommunityPost.owner_id == owner).values(
        status="withdrawn", owner_id=None, retired_at=datetime.now(UTC),
        version=CommunityPost.version + 1, title="已清理的分享", author="", city="", body="",
        avatar=0, cover=None, stops=[], media_ids=[],
    ))
    await db.execute(update(CommunityReport).where(CommunityReport.reporter_id == owner).values(reporter_id=None))
    await db.execute(update(CommunityAppeal).where(CommunityAppeal.owner_id == owner).values(owner_id=None))
    await db.execute(delete(CommunityNotice).where(CommunityNotice.owner_id == owner))


async def expire_community_records():
    now = datetime.now(UTC)
    async with session_factory.begin() as db:
        appeal_needs_case = exists().where(
            CommunityAppeal.action_id == CommunityAudit.id,
            CommunityAppeal.status == "open",
            CommunityAudit.action == "post_hidden",
            CommunityAudit.target_id == CommunityCase.post_id,
        )
        await db.execute(delete(CommunityCase).where(
            CommunityCase.resolved_at < now - EVIDENCE_AGE, ~appeal_needs_case
        ))
        # Keep the current and reported revisions. Retired authors' unreported text
        # is purged; a retained report can still be investigated.
        current = exists().where(
            CommunityPost.id == CommunityPostRevision.post_id,
            CommunityPost.revision == CommunityPostRevision.revision,
            CommunityPost.owner_id.is_not(None) | (CommunityPost.status != "withdrawn"),
        )
        await db.execute(delete(CommunityPostRevision).where(
            CommunityPostRevision.created_at < now - EVIDENCE_AGE, ~current, ~reported_revision(),
        ))
        await db.execute(delete(CommunityNotice).where(CommunityNotice.created_at < now - AUDIT_AGE))
        open_appeal = exists().where(CommunityAppeal.action_id == CommunityAudit.id, CommunityAppeal.status == "open")
        await db.execute(delete(CommunityAudit).where(CommunityAudit.created_at < now - AUDIT_AGE, ~open_appeal))
        waiting = await db.scalar(select(func.count()).select_from(CommunityCase).where(
            CommunityCase.status == "open", CommunityCase.created_at < now - timedelta(hours=24),
        ))
        if waiting:
            logger.warning("Community moderation: %d cases have been open for over 24 hours", waiting)


def reported_revision():
    return exists().where(
        CommunityReport.post_id == CommunityPostRevision.post_id,
        CommunityReport.revision == CommunityPostRevision.revision,
    )


async def community_retention_task():
    while True:
        try:
            await expire_community_records()
        except Exception as exc:
            logger.warning("Community retention cleanup will retry (%s)", type(exc).__name__)
        await asyncio.sleep(3600)
