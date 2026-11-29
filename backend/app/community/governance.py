import hashlib
import os
import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .models import CommunityAppeal, CommunityAudit, CommunityCase, CommunityNotice, CommunityPost, CommunityPostRevision, CommunityProfile, CommunityRelease, CommunityReport

PAGE_SIZE = 24
REPORT_PRIORITIES = ("privacy", "safety")
APPEALABLE = ("post_hidden", "user_restricted")


def fail(status: int, message: str):
    return HTTPException(status, detail=message)


async def member_profile(db, owner: UUID, *, lock=False):
    if not lock:
        return await db.get(CommunityProfile, owner)
    await db.execute(insert(CommunityProfile).values(owner_id=owner).on_conflict_do_nothing())
    return await db.get(CommunityProfile, owner, with_for_update=True, populate_existing=True)


async def release_state(db, *, lock=False):
    query = select(CommunityRelease).where(CommunityRelease.id == 1)
    return await db.scalar(query.with_for_update(read=True) if lock else query)


def read_only(state, request):
    auth = getattr(request.app.state, "auth_service", None)
    mode = auth.config.mode if auth is not None else None
    return (state is None or state.read_only or mode == "public_demo"
            or (mode == "production" and os.environ.get("ROAMSYNC_COMMUNITY_PRODUCTION_WRITES_ENABLED") != "1"))


async def ensure_can_contribute(db, request, owner, *, lock=False):
    settings = await release_state(db, lock=lock)
    if read_only(settings, request):
        raise fail(503, "社区当前暂停发布、编辑和上传。")
    profile = await member_profile(db, owner, lock=lock)
    if restricted(profile):
        raise fail(403, "该账号暂时不能发布、编辑或上传，请查看社区通知。")
    return profile


def restricted(profile):
    return bool(profile and profile.restricted_until and profile.restricted_until > datetime.now(UTC))


async def owned_post(db, owner, post_id, *, lock=False):
    query = select(CommunityPost).where(CommunityPost.id == post_id, CommunityPost.owner_id == owner)
    return await db.scalar(query.with_for_update() if lock else query)


async def visible_post(db, post_id, *, lock=False, samples_only=False):
    query = select(CommunityPost).where(CommunityPost.id == post_id, CommunityPost.status == "published")
    if samples_only:
        query = query.where(CommunityPost.owner_id.is_(None))
    result = await db.scalar(query.with_for_update(read=True) if lock else query)
    if result is None:
        raise fail(404, "这条分享已移除。")
    return result


def save_revision(db, post):
    db.add(CommunityPostRevision(post_id=post.id, revision=post.revision, snapshot={
        key: getattr(post, key) for key in ("kind", "title", "body", "city", "author", "avatar", "stops", "cover", "media_ids")
    }))


def check_version(row, version):
    if row.version != version:
        raise fail(409, "内容已在别处更新，请刷新后再操作。")


def clean_reason(reason):
    reason = re.sub(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", "[联系方式]", reason)
    return re.sub(r"(?<!\d)(?:\+?86[ -]?)?1[3-9]\d{9}(?!\d)", "[联系方式]", reason)


def recusal_key(owner):
    return hashlib.sha256(f"community-case:{owner}".encode()).hexdigest()


def audit(db, actor, action, reason, *, target=None, subject=None, before="", after=""):
    record = CommunityAudit(id=uuid4(), actor_id=actor, target_id=target, subject_id=subject,
                            action=action, reason=clean_reason(reason), before=before, after=after)
    db.add(record)
    return record.id


def notice(db, owner, title, message, action_id=None):
    if owner is not None:
        db.add(CommunityNotice(owner_id=owner, title=title, message=clean_reason(message), action_id=action_id))


async def close_case(db, case, decision):
    case.status, case.resolution = "resolved", decision
    case.resolved_at = datetime.now(UTC)
    case.version += 1
    reporters = await db.scalars(select(CommunityReport.reporter_id)
                                 .where(CommunityReport.case_id == case.id).distinct())
    for reporter in reporters:
        notice(db, reporter, "举报已处理", "相关分享已下架。" if decision == "hide" else "举报已核查。")


async def open_case(db, post_id):
    case = await db.scalar(select(CommunityCase).where(
        CommunityCase.post_id == post_id, CommunityCase.status == "open"
    ).with_for_update())
    if case is None:
        case = CommunityCase(post_id=post_id)
        db.add(case)
        await db.flush()
    return case


async def update_case_version(db, post_id):
    case = await db.scalar(select(CommunityCase).where(
        CommunityCase.post_id == post_id, CommunityCase.status == "open"
    ).with_for_update())
    if case is not None:
        case.version += 1


def attrs(row, *names):
    return {name: getattr(row, name) for name in names}


async def paginate(db, query, offset, project):
    rows = (await db.scalars(query.offset(offset).limit(PAGE_SIZE + 1))).all()
    return page(rows, offset, project)


def page(rows, offset, project):
    return {"items": [project(row) for row in rows[:PAGE_SIZE]],
            "next_offset": offset + PAGE_SIZE if len(rows) > PAGE_SIZE else None}
