from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select

from app.auth.community_access import lock_staff_authorization, require_any_staff, require_staff, require_system_admin
from app.auth.models import AuthAccount
from app.database import get_session
from .contracts import Decision, ReleaseInput, RestrictionInput
from .governance import (
    REPORT_PRIORITIES, attrs, audit, check_version, clean_reason, close_case, fail, member_profile, notice,
    page, paginate, read_only, recusal_key,
)
from .media import uploads_enabled
from .models import (
    CommunityAppeal, CommunityAudit, CommunityCase, CommunityImport, CommunityPost,
    CommunityPostRevision, CommunityProfile, CommunityRelease, CommunityReport,
)
from .service import post_view

router = APIRouter(prefix="/api/v1/admin/community", tags=["community administration"])
moderator = Depends(require_staff)
system_admin = Depends(require_system_admin)
database = Depends(get_session)
offset_arg = Query(0, ge=0, le=100000)
status_arg = Query("", max_length=16)
search_arg = Query("", max_length=80)
case_fields = ("id", "post_id", "status", "version", "resolution", "created_at")
audit_fields = ("id", "actor_id", "target_id", "subject_id", "action", "reason", "before", "after", "created_at")
appeal_fields = ("id", "action_id", "owner_id", "reason", "status", "version", "resolution", "created_at")
business_timezone = ZoneInfo("Asia/Shanghai")


reader = Depends(require_any_staff)


def admin_post(post):
    return {**post_view(post), "owner_id": post.owner_id, "published_at": post.published_at}


def search_for(value):
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/posts")
async def posts(actor: UUID = moderator, db=database, q: str = search_arg, status: str = status_arg, offset: int = offset_arg):
    query = select(CommunityPost)
    if q:
        term = f"%{search_for(q)}%"
        query = query.where(or_(CommunityPost.title.ilike(term), CommunityPost.city.ilike(term), CommunityPost.author.ilike(term)))
    if status:
        query = query.where(CommunityPost.status == status)
    return await paginate(db, query.order_by(CommunityPost.published_at.desc(), CommunityPost.id), offset, admin_post)


@router.get("/cases")
async def cases(actor: UUID = moderator, db=database, q: str = search_arg, status: str = status_arg, offset: int = offset_arg):
    report_count = select(func.count()).where(CommunityReport.case_id == CommunityCase.id).correlate(CommunityCase).scalar_subquery()
    priority = select(CommunityReport.id).where(CommunityReport.case_id == CommunityCase.id,
                                              CommunityReport.category.in_(REPORT_PRIORITIES)).exists()
    query = select(CommunityCase, CommunityPost.title, report_count, priority).join(
        CommunityPost, CommunityPost.id == CommunityCase.post_id
    )
    if status:
        query = query.where(CommunityCase.status == status)
    if q:
        query = query.where(CommunityPost.title.ilike(f"%{search_for(q)}%"))
    rows = (await db.execute(query.order_by((CommunityCase.status == "open").desc(), priority.desc(),
                                          CommunityCase.created_at, CommunityCase.id).offset(offset).limit(25))).all()
    return page(rows, offset, lambda row: {**attrs(row[0], *case_fields), "title": row[1], "report_count": row[2], "priority": row[3]})


@router.get("/cases/{case_id}")
async def case_detail(case_id: UUID, actor: UUID = moderator, db=database):
    case = await db.get(CommunityCase, case_id)
    if case is None:
        raise fail(404, "找不到该举报案件。")
    post = await db.get(CommunityPost, case.post_id)
    reports = (await db.execute(select(CommunityReport, CommunityPostRevision.snapshot)
        .outerjoin(CommunityPostRevision, (CommunityPostRevision.post_id == CommunityReport.post_id)
                   & (CommunityPostRevision.revision == CommunityReport.revision))
        .where(CommunityReport.case_id == case.id)
        .order_by(CommunityReport.created_at, CommunityReport.id).limit(100))).all()
    return {**attrs(case, *case_fields), "title": post.title, "post": admin_post(post),
            "report_count": await db.scalar(select(func.count()).where(CommunityReport.case_id == case.id)),
            "reports": [{**attrs(report, "id", "category", "description", "revision", "created_at"),
                         "snapshot": snapshot} for report, snapshot in reports]}


async def moderate_post(db, actor, post, action, reason):
    if post.owner_id == actor:
        raise fail(403, "请由其他管理员处理你的分享。")
    next_status = {"hide": ("published", "hidden"), "restore": ("hidden", "published")}.get(action)
    if next_status is None:
        raise fail(422, "该操作不适用于帖子。")
    if post.status != next_status[0]:
        raise fail(409, "该帖子当前状态已变化。")
    post.status = next_status[1]
    post.version += 1
    event = audit(db, actor, "post_hidden" if action == "hide" else "post_restored", reason,
                  target=post.id, subject=post.owner_id, before=next_status[0], after=next_status[1])
    notice(db, post.owner_id, "帖子已下架" if action == "hide" else "帖子已恢复", reason, event)
    if action == "hide":
        case = await db.scalar(select(CommunityCase).where(
            CommunityCase.post_id == post.id, CommunityCase.status == "open"
        ).with_for_update())
        if case:
            if await db.scalar(select(CommunityReport.id).where(
                CommunityReport.case_id == case.id, CommunityReport.recusal_key == recusal_key(actor)
            ).limit(1)):
                raise fail(403, "请由其他管理员处理你举报的分享。")
            await close_case(db, case, "hide")
    return event


@router.post("/posts/{post_id}/decision")
async def post_decision(post_id: UUID, data: Decision, request: Request, actor: UUID = moderator, db=database):
    await lock_staff_authorization(db, request, "community_moderator")
    post = await db.get(CommunityPost, post_id, with_for_update=True)
    if post is None:
        raise fail(404, "找不到该帖子。")
    check_version(post, data.expected_version)
    await moderate_post(db, actor, post, data.action, data.reason)
    await db.commit()
    return admin_post(post)


@router.post("/cases/{case_id}/decision")
async def case_decision(case_id: UUID, data: Decision, request: Request, actor: UUID = moderator, db=database):
    await lock_staff_authorization(db, request, "community_moderator")
    if data.action not in ("dismiss", "hide"):
        raise fail(422, "该操作不适用于举报案件。")
    post_id = await db.scalar(select(CommunityCase.post_id).where(CommunityCase.id == case_id))
    if post_id is None:
        raise fail(404, "找不到该举报案件。")
    post = await db.get(CommunityPost, post_id, with_for_update=True)
    case = await db.get(CommunityCase, case_id, with_for_update=True, populate_existing=True)
    if case is None or post is None:
        raise fail(404, "找不到该举报案件。")
    check_version(case, data.expected_version)
    if case.status != "open":
        raise fail(409, "该举报案件已处理。")
    own_report = await db.scalar(select(CommunityReport.id).where(CommunityReport.case_id == case.id,
                                                               CommunityReport.recusal_key == recusal_key(actor)).limit(1))
    if post.owner_id == actor or own_report:
        raise fail(403, "请由其他管理员处理该案件。")
    if data.action == "hide" and post.status == "published":
        await moderate_post(db, actor, post, data.action, data.reason)
    else:
        if data.action == "hide":
            raise fail(409, "帖子已撤回，请在核查证据后结案。")
        await close_case(db, case, "dismiss")
    audit(db, actor, "case_resolved", data.reason, target=case.id, before="open", after=data.action)
    await db.commit()
    return attrs(case, *case_fields)


@router.get("/appeals")
async def appeals(actor: UUID = moderator, db=database, status: str = status_arg, offset: int = offset_arg):
    query = select(CommunityAppeal, CommunityAudit.action, CommunityAudit.target_id,
                   CommunityAudit.reason, CommunityPost.title).join(
        CommunityAudit, CommunityAudit.id == CommunityAppeal.action_id
    ).outerjoin(
        CommunityPost, (CommunityPost.id == CommunityAudit.target_id) & (CommunityAudit.action == "post_hidden")
    )
    if status:
        query = query.where(CommunityAppeal.status == status)
    rows = (await db.execute(query.order_by(CommunityAppeal.created_at, CommunityAppeal.id).offset(offset).limit(25))).all()
    return page(rows, offset, lambda row: {**attrs(row[0], *appeal_fields), "action": row[1], "target_id": row[2],
                                          "original_reason": row[3], "target_title": row[4]})


@router.post("/appeals/{appeal_id}/decision")
async def appeal_decision(appeal_id: UUID, data: Decision, request: Request, actor: UUID = moderator, db=database):
    await lock_staff_authorization(db, request, "community_moderator")
    if data.action not in ("uphold", "reverse"):
        raise fail(422, "该操作不适用于申诉。")
    appeal = await db.get(CommunityAppeal, appeal_id, with_for_update=True)
    if appeal is None:
        raise fail(404, "找不到该申诉。")
    check_version(appeal, data.expected_version)
    if appeal.status != "open":
        raise fail(409, "该申诉已处理。")
    original = await db.get(CommunityAudit, appeal.action_id)
    if actor in {original.actor_id, appeal.owner_id}:
        raise fail(403, "请由其他管理员复核。")
    if data.action == "reverse":
        await reverse_action(db, actor, original, data.reason)
    appeal.status, appeal.resolution = data.action, data.reason
    appeal.resolved_at = datetime.now(UTC)
    appeal.version += 1
    audit(db, actor, "appeal_resolved", data.reason, target=appeal.id, subject=appeal.owner_id, before="open", after=data.action)
    notice(db, appeal.owner_id, "申诉已处理", data.reason)
    await db.commit()
    return attrs(appeal, *appeal_fields)


async def reverse_action(db, actor, original, reason):
    if original.action == "post_hidden":
        post = await db.get(CommunityPost, original.target_id, with_for_update=True)
        newest = await db.scalar(select(CommunityAudit.id).where(
            CommunityAudit.target_id == original.target_id,
            CommunityAudit.action.in_(("post_hidden", "post_restored")),
        ).order_by(CommunityAudit.created_at.desc()).limit(1))
        if post is None or post.status != "hidden" or newest != original.id:
            raise fail(409, "原下架决定已失效，不能恢复该帖子。")
        await moderate_post(db, actor, post, "restore", reason)
    elif original.subject_id and await db.get(AuthAccount, original.subject_id):
        profile = await member_profile(db, original.subject_id, lock=True)
        if profile.restriction_action_id != original.id:
            raise fail(409, "原禁发决定已失效，请查看最新决定。")
        set_restriction(db, actor, profile, 0, reason)


@router.get("/users")
async def users(actor: UUID = reader, db=database, q: str = search_arg, offset: int = offset_arg):
    query = select(AuthAccount.id, CommunityProfile).outerjoin(CommunityProfile, CommunityProfile.owner_id == AuthAccount.id)
    if q:
        try:
            identity = UUID(q)
        except ValueError:
            query = query.where(CommunityProfile.nickname.ilike(f"%{search_for(q)}%"))
        else:
            query = query.where(AuthAccount.id == identity)
    rows = (await db.execute(query.order_by(AuthAccount.created_at.desc(), AuthAccount.id).offset(offset).limit(25))).all()
    return page(rows, offset, lambda row: {"id": row[0], **(
        attrs(row[1], "nickname", "avatar", "restricted_until", "restriction_reason") if row[1] else
        {"nickname": "", "avatar": 0, "restricted_until": None, "restriction_reason": None}
    )})


def set_restriction(db, actor, profile, days, reason):
    old = profile.restricted_until.isoformat() if profile.restricted_until else "active"
    profile.restricted_until = datetime.now(UTC) + timedelta(days=days) if days else None
    profile.restriction_reason = clean_reason(reason) if days else None
    action = audit(db, actor, "user_restricted" if days else "user_unrestricted", reason,
                   target=profile.owner_id, subject=profile.owner_id, before=old,
                   after=profile.restricted_until.isoformat() if days else "active")
    profile.restriction_action_id = action if days else None
    notice(db, profile.owner_id, f"社区发布限制 {days} 天" if days else "社区发布限制已解除", reason, action)


@router.put("/users/{owner_id}/restriction")
async def restriction(owner_id: UUID, data: RestrictionInput, request: Request, actor: UUID = moderator, db=database):
    await lock_staff_authorization(db, request, "community_moderator")
    if actor == owner_id:
        raise fail(403, "请由其他管理员处理该账号。")
    if await db.get(AuthAccount, owner_id) is None:
        raise fail(404, "找不到该账号。")
    profile = await member_profile(db, owner_id, lock=True)
    set_restriction(db, actor, profile, data.days, data.reason)
    await db.commit()
    return {"id": owner_id, **attrs(profile, "restricted_until", "restriction_reason")}


@router.get("/audit")
async def audit_history(actor: UUID = system_admin, db=database, q: str = search_arg, offset: int = offset_arg,
                        from_date: date | None = None, to_date: date | None = None):
    query = select(CommunityAudit)
    if q:
        try:
            identity = UUID(q)
        except ValueError:
            query = query.where(CommunityAudit.action.ilike(f"%{search_for(q)}%"))
        else:
            query = query.where(CommunityAudit.actor_id == identity)
    if from_date:
        query = query.where(CommunityAudit.created_at >= datetime.combine(from_date, time.min, tzinfo=business_timezone))
    if to_date:
        query = query.where(CommunityAudit.created_at <= datetime.combine(to_date, time.max, tzinfo=business_timezone))
    return await paginate(db, query.order_by(CommunityAudit.created_at.desc(), CommunityAudit.id),
                          offset, lambda row: attrs(row, *audit_fields))


@router.get("/stats")
async def stats(actor: UUID = reader, db=database):
    posted = select(func.count()).select_from(CommunityPost).where(CommunityPost.status == "published").scalar_subquery()
    hidden = select(func.count()).select_from(CommunityPost).where(CommunityPost.status == "hidden").scalar_subquery()
    pending = select(func.count()).select_from(CommunityCase).where(CommunityCase.status == "open").scalar_subquery()
    appeals = select(func.count()).select_from(CommunityAppeal).where(CommunityAppeal.status == "open").scalar_subquery()
    imports = select(func.count()).select_from(CommunityImport).scalar_subquery()
    oldest = select(func.min(CommunityCase.created_at)).where(CommunityCase.status == "open").scalar_subquery()
    duration = func.extract("epoch", CommunityCase.resolved_at - CommunityCase.created_at) / 60
    median = select(func.percentile_cont(0.5).within_group(duration)).where(CommunityCase.resolved_at.is_not(None)).scalar_subquery()
    values = (await db.execute(select(posted, pending, hidden, appeals, imports, oldest, median))).one()
    return dict(zip(("posts", "open_cases", "hidden_posts", "open_appeals", "imports", "oldest_open_at", "median_resolution_minutes"), values))


@router.get("/settings")
async def settings(request: Request, actor: UUID = system_admin, db=database):
    state = await db.get(CommunityRelease, 1)
    return {"read_only": read_only(state, request), "uploads_enabled": uploads_enabled()}


@router.put("/settings")
async def update_settings(data: ReleaseInput, request: Request, actor: UUID = system_admin, db=database):
    await lock_staff_authorization(db, request, "system_admin")
    state = await db.get(CommunityRelease, 1, with_for_update=True)
    if state is None:
        raise fail(503, "社区配置不可用。")
    if state.read_only != data.read_only:
        audit(db, actor, "release_settings_changed", "调整社区写入权限", before=str(state.read_only), after=str(data.read_only))
        state.read_only = data.read_only
    await db.commit()
    return {"read_only": read_only(state, request), "uploads_enabled": uploads_enabled()}
