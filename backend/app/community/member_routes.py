from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.database import get_session
from .access import signed_owner
from .contracts import AppealInput, ProfileUpdate, ReportInput
from .governance import APPEALABLE, attrs, fail, member_profile, open_case, page, paginate, read_only, recusal_key, restricted
from .media import uploads_enabled
from .models import CommunityAppeal, CommunityAudit, CommunityCase, CommunityNotice, CommunityPost, CommunityRelease, CommunityReport
from .service import post_view

router = APIRouter(prefix="/api/v1/community", tags=["community member"])
member = Depends(signed_owner)
database = Depends(get_session)
report_fields = ("id", "post_id", "category", "description", "created_at")


@router.get("/me")
async def me(request: Request, owner: UUID = member, db=database):
    profile = await member_profile(db, owner)
    settings = await db.get(CommunityRelease, 1)
    reading_only = read_only(settings, request)
    blocked = restricted(profile)
    return {"nickname": profile.nickname if profile else "", "avatar": profile.avatar if profile else 0,
            "can_publish": not blocked and not reading_only, "read_only": reading_only,
            "restricted_until": profile.restricted_until if blocked else None,
            "restriction_reason": profile.restriction_reason if blocked else None,
            "uploads_enabled": uploads_enabled()}


@router.put("/me/profile")
async def update_profile(data: ProfileUpdate, owner: UUID = member, db=database):
    profile = await member_profile(db, owner, lock=True)
    profile.nickname, profile.avatar = data.nickname, data.avatar
    await db.commit()
    return attrs(profile, "nickname", "avatar")


@router.get("/me/posts")
async def my_posts(owner: UUID = member, db=database, offset: int = Query(0, ge=0, le=100000)):
    query = select(CommunityPost).where(CommunityPost.owner_id == owner).order_by(
        CommunityPost.published_at.desc(), CommunityPost.id
    )
    return await paginate(db, query, offset, lambda post: post_view(post, owner=owner))


@router.post("/posts/{post_id}/reports", status_code=201)
async def report(post_id: UUID, data: ReportInput, request: Request, owner: UUID = member, db=database):
    post = await db.get(CommunityPost, post_id, with_for_update=True)
    if post is None or post.status != "published":
        raise fail(404, "这条分享已移除。")
    if post.owner_id == owner:
        raise fail(422, "可以在「我的发布」中撤回自己的分享。")
    if data.expected_revision is not None and data.expected_revision != post.revision:
        raise fail(409, "分享已修改，请刷新后再举报。")
    previous = (await db.execute(select(CommunityReport, CommunityCase)
        .join(CommunityCase, CommunityReport.case_id == CommunityCase.id)
        .where(CommunityReport.reporter_id == owner, CommunityReport.post_id == post.id,
               CommunityReport.revision == post.revision))).one_or_none()
    if previous:
        return report_view(previous)
    request.app.state.product_quota.check("community_report", str(owner), per_key=8, total=80)
    case = await open_case(db, post.id)
    case.version += 1
    submission = CommunityReport(case_id=case.id, post_id=post.id, reporter_id=owner,
                                 recusal_key=recusal_key(owner), revision=post.revision,
                                 category=data.category, description=data.description)
    db.add(submission)
    await db.commit()
    return report_view((submission, case))


@router.get("/me/reports")
async def my_reports(owner: UUID = member, db=database, offset: int = Query(0, ge=0, le=100000)):
    rows = (await db.execute(select(CommunityReport, CommunityCase)
        .join(CommunityCase, CommunityReport.case_id == CommunityCase.id)
        .where(CommunityReport.reporter_id == owner)
        .order_by(CommunityReport.created_at.desc(), CommunityReport.id).offset(offset).limit(25))).all()
    return page(rows, offset, report_view)


def report_view(row):
    report, case = row
    return {**attrs(report, *report_fields), "status": case.status, "resolution": case.resolution}


@router.get("/me/notifications")
async def my_notifications(owner: UUID = member, db=database, offset: int = Query(0, ge=0, le=100000)):
    rows = (await db.execute(select(CommunityNotice, CommunityAudit, CommunityAppeal)
        .outerjoin(CommunityAudit, CommunityAudit.id == CommunityNotice.action_id)
        .outerjoin(CommunityAppeal, CommunityAppeal.action_id == CommunityAudit.id)
        .where(CommunityNotice.owner_id == owner)
        .order_by(CommunityNotice.created_at.desc(), CommunityNotice.id).offset(offset).limit(25))).all()
    return page(rows, offset, lambda row: {
        **attrs(row[0], "id", "action_id", "title", "message", "read_at", "created_at"),
        "can_appeal": bool(row[1] and row[1].action in APPEALABLE and row[2] is None),
        "appeal_status": row[2].status if row[2] else None,
    })


@router.post("/notifications/{notice_id}/read", status_code=204)
async def read_notification(notice_id: UUID, owner: UUID = member, db=database):
    row = await db.scalar(select(CommunityNotice).where(CommunityNotice.id == notice_id, CommunityNotice.owner_id == owner)
                          .with_for_update())
    if row is None:
        raise fail(404, "找不到这条通知。")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
    await db.commit()
    return Response(status_code=204)


@router.post("/actions/{action_id}/appeals", status_code=201)
async def appeal(action_id: UUID, data: AppealInput, request: Request, owner: UUID = member, db=database):
    action = await db.get(CommunityAudit, action_id)
    if action is None or action.subject_id != owner or action.action not in APPEALABLE:
        raise fail(404, "找不到可申诉的决定。")
    request.app.state.product_quota.check("community_appeal", str(owner), per_key=6, total=60)
    submission = await db.scalar(insert(CommunityAppeal).values(
        action_id=action_id, owner_id=owner, reason=data.reason, status="open", version=1,
    ).on_conflict_do_nothing(index_elements=["action_id"]).returning(CommunityAppeal))
    if submission is None:
        submission = await db.scalar(select(CommunityAppeal).where(CommunityAppeal.action_id == action_id))
    await db.commit()
    return attrs(submission, "id", "action_id", "status", "version", "created_at")
