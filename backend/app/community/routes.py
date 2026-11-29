import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import JSON, delete, func, select, type_coerce
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from .access import optional_owner, signed_owner
from .contracts import ConfirmImport, ConfirmShare, EditPost, ImportRequest, Kind, ShareRequest
from .governance import check_version, ensure_can_contribute, member_profile, owned_post, release_state, save_revision, update_case_version, visible_post
from .media import attach_media, validate_attachments
from .models import CommunityBookmark, CommunityPost, CommunityPublish
from .service import COVERS, city_name, confirm_import, draft_post, fail, import_preview, owned_day, post_view, public_cover

router = APIRouter(prefix="/api/v1", tags=["community"])
db_session = Depends(get_session)
page_size = 24


@router.get("/community/posts")
async def feed(request: Request, db: AsyncSession = db_session, city: str = Query("", max_length=100),
               kind: Kind | None = None, duration: Literal["half_day", "full_day"] | None = None,
               mine: bool = False, offset: int = Query(0, ge=0, le=100000)):
    owner = signed_owner(request) if mine else optional_owner(request)
    bookmark = select(CommunityBookmark.post_id).where(
        CommunityBookmark.post_id == CommunityPost.id, CommunityBookmark.owner_id == owner
    ).exists()
    visibility = [CommunityPost.status == "published"]
    if not request.app.state.account_access:
        visibility.append(CommunityPost.owner_id.is_(None))
    items = select(CommunityPost, bookmark.label("bookmarked")).where(*visibility)
    if mine:
        items = items.where(bookmark)
    if city:
        items = items.where(CommunityPost.city == city_name(city))
    if kind:
        items = items.where(CommunityPost.kind == kind)
    if duration:
        stops = func.json_array_elements(CommunityPost.stops).table_valued("value")
        stop = type_coerce(stops.c.value, JSON)
        first = func.min(stop["offset_minutes"].as_integer())
        last = func.max(stop["offset_minutes"].as_integer() + stop["duration_minutes"].as_integer())
        span = select(last - first).select_from(stops).correlate(CommunityPost).scalar_subquery()
        items = items.where(CommunityPost.kind == "route", span <= 360 if duration == "half_day" else span > 360)
    results = (await db.execute(items.order_by(CommunityPost.published_at.desc(), CommunityPost.id).offset(offset).limit(page_size + 1))).all()
    cities = (await db.scalars(select(CommunityPost.city).where(*visibility).distinct().order_by(CommunityPost.city))).all()
    return {
        "items": [post_view(post, saved, owner) for post, saved in results[:page_size]],
        "cities": cities, "next_offset": offset + page_size if len(results) > page_size else None,
    }


@router.get("/community/covers")
async def covers(city: str = Query(min_length=1, max_length=100)):
    items = [public_cover(filename) for filename, (entry, _) in COVERS.items()
             if city_name(entry["city"]) == city_name(city)]
    return {"items": [item for item in items if item]}


@router.get("/community/posts/{post_id}")
async def detail(post_id: UUID, request: Request, db: AsyncSession = db_session):
    owner = optional_owner(request)
    saved = await db.get(CommunityBookmark, (owner, post_id)) if owner else None
    return post_view(await visible_post(db, post_id, samples_only=not request.app.state.account_access), bool(saved), owner)


def fingerprint(request, owner, values):
    public_values = {key: value for key, value in values.items() if key != "owner_id"}
    return request.app.state.auth_service.digest(
        "community-share", f"{owner}:{json.dumps(public_values, sort_keys=True)}",
    )


@router.post("/community/share/preview")
async def share_preview(data: ShareRequest, request: Request, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    profile = await ensure_can_contribute(db, request, owner)
    await validate_attachments(db, owner, data.media_ids)
    values = await draft_post(db, owner, data)
    values["avatar"] = profile.avatar if profile else 0
    if profile and profile.nickname:
        values["author"] = profile.nickname
    preview = CommunityPost(**values)
    return {**post_view(preview, owner=owner), "fingerprint": fingerprint(request, owner, values)}


@router.post("/community/posts", status_code=201)
async def publish(data: ConfirmShare, request: Request, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    request_id = data.request_id or uuid5(owner, data.fingerprint)
    await release_state(db, lock=True)
    await member_profile(db, owner, lock=True)
    receipt = await db.get(CommunityPublish, (owner, request_id))
    if receipt:
        if receipt.fingerprint != data.fingerprint:
            raise fail(409, "这次提交已用于另一份分享。")
        post = await owned_post(db, owner, receipt.post_id)
        if post is None or post.status != "published":
            raise fail(409, "这份分享已发布过，当前无法公开查看。")
        return post_view(post, owner=owner)
    request.app.state.product_quota.check("community_publish", str(owner), per_key=8, total=40)
    profile = await ensure_can_contribute(db, request, owner, lock=True)
    values = await draft_post(db, owner, data, lock=True)
    values["avatar"] = profile.avatar
    if profile.nickname:
        values["author"] = profile.nickname
    if fingerprint(request, owner, values) != data.fingerprint:
        raise fail(409, "分享内容已变化，请重新预览。")
    post = CommunityPost(**values)
    db.add(post)
    await db.flush()
    await attach_media(db, owner, data.media_ids, post.id)
    save_revision(db, post)
    db.add(CommunityPublish(owner_id=owner, request_id=request_id, fingerprint=data.fingerprint, post_id=post.id))
    await db.commit()
    return post_view(post, owner=owner)


@router.delete("/community/posts/{post_id}", status_code=204)
async def withdraw(post_id: UUID, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    post = await owned_post(db, owner, post_id, lock=True)
    if post is None:
        raise fail(404, "找不到你的分享。")
    if post.status != "withdrawn":
        post.status = "withdrawn"
        post.retired_at = datetime.now(UTC)
        post.version += 1
        await update_case_version(db, post.id)
    await db.commit()
    return Response(status_code=204)


@router.put("/community/posts/{post_id}")
async def edit(post_id: UUID, data: EditPost, request: Request, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    await ensure_can_contribute(db, request, owner, lock=True)
    post = await owned_post(db, owner, post_id, lock=True)
    if post is None or post.status != "published":
        raise fail(404, "找不到可编辑的分享。")
    check_version(post, data.expected_version)
    if data.media_ids is not None:
        await attach_media(db, owner, data.media_ids, post.id)
        post.media_ids = [str(media_id) for media_id in data.media_ids]
    post.title, post.body = data.title, data.body
    post.revision += 1
    post.version += 1
    await update_case_version(db, post.id)
    save_revision(db, post)
    await db.commit()
    return post_view(post, owner=owner)


@router.put("/community/bookmarks/{post_id}", status_code=204)
async def save_bookmark(post_id: UUID, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    await visible_post(db, post_id, lock=True)
    await db.execute(insert(CommunityBookmark).values(owner_id=owner, post_id=post_id).on_conflict_do_nothing())
    await db.commit()
    return Response(status_code=204)


@router.delete("/community/bookmarks/{post_id}", status_code=204)
async def remove_bookmark(post_id: UUID, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    await db.execute(delete(CommunityBookmark).where(CommunityBookmark.owner_id == owner, CommunityBookmark.post_id == post_id))
    await db.commit()
    return Response(status_code=204)


@router.post("/community/posts/{post_id}/import-preview")
async def preview_import(post_id: UUID, data: ImportRequest, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    day, trip = await owned_day(db, owner, data.day_id)
    preview = await import_preview(db, await visible_post(db, post_id), day, trip, data)
    for stop in preview["stops"]:
        stop.pop("provider_id", None)
    return preview


@router.post("/community/posts/{post_id}/imports")
async def import_route(post_id: UUID, data: ConfirmImport, request: Request, owner: UUID = Depends(signed_owner), db: AsyncSession = db_session):
    return await confirm_import(db, owner, post_id, data, base_path=request.app.state.auth_service.config.base_path)
