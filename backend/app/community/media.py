"""Private media storage and authorization for community uploads."""

import asyncio
from datetime import UTC, datetime, timedelta
from io import BytesIO
import logging
import os
from pathlib import Path
from uuid import UUID, uuid4

from anyio import CapacityLimiter, fail_after, to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from PIL import Image, ImageOps
from sqlalchemy import String, case, cast, func, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.account_scope import account_id
from app.auth.community_access import require_staff
from app.config import get_settings
from app.database import get_session, session_factory
from .media_models import CommunityMedia
from .models import CommunityPost, CommunityPostRevision, CommunityReport


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["Community media"])
UPLOAD_BYTES = 8 * 1024 * 1024
IMAGE_PIXELS = 24_000_000
MAX_EDGE = 1600
MAX_IMAGES = 4
DRAFT_AGE = timedelta(hours=24)
RETIRED_AGE = timedelta(days=90)
UPLOAD_TYPES = {"image/jpeg", "image/png", "image/webp", "application/octet-stream"}
IMAGE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_upload_capacity = CapacityLimiter(2)


def problem(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message}, headers={"Cache-Control": "no-store"})


class PrivateMediaStore:
    def __init__(self, root: Path):
        self.root = root

    def path(self, media_id: UUID) -> Path:
        return self.root / f"{media_id.hex}.jpg"

    def write(self, media_id: UUID, contents: bytes):
        path = self.path(media_id)
        created = False
        try:
            with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
                created = True
                out.write(contents)
                out.flush()
                os.fsync(out.fileno())
        except BaseException:
            if created:
                path.unlink(missing_ok=True)
            raise

    def read(self, media_id: UUID, expected_bytes: int) -> bytes:
        path = self.path(media_id)
        if path.is_symlink():
            raise FileNotFoundError()
        with path.open("rb") as file:
            result = file.read(min(expected_bytes, UPLOAD_BYTES) + 1)
        if len(result) != expected_bytes or expected_bytes > UPLOAD_BYTES:
            raise OSError("Invalid persisted media length")
        return result

    def delete(self, media_id: UUID):
        self.path(media_id).unlink(missing_ok=True)

    def old_files(self, before: datetime) -> list[UUID]:
        files = []
        cutoff = before.timestamp()
        for entry in self.root.glob("*.jpg"):
            try:
                candidate = UUID(hex=entry.stem)
                if self.path(candidate) == entry and not entry.is_symlink() and entry.is_file():
                    if entry.stat().st_mtime <= cutoff:
                        files.append(candidate)
            except (FileNotFoundError, ValueError):
                continue
        return files


def private_store() -> PrivateMediaStore:
    configured = get_settings().community_media_dir
    path = Path(configured)
    try:
        if configured and path.is_absolute() and path.is_dir():
            return PrivateMediaStore(path.resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        pass
    raise problem(503, "community_media_storage_unavailable", "图片存储暂时不可用。")


def uploads_enabled() -> bool:
    return get_settings().community_uploads_enabled


def _normalize_image(payload: bytes) -> tuple[bytes, int, int]:
    try:
        with Image.open(BytesIO(payload), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > IMAGE_PIXELS or getattr(source, "n_frames", 1) != 1:
                raise problem(422, "community_media_dimensions", "请上传不超过 2400 万像素的静态图片。")
            with ImageOps.exif_transpose(source) as image:
                image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                with image.convert("RGBA") as pixels:
                    with Image.new("RGB", pixels.size, "white") as clean:
                        clean.paste(pixels, mask=pixels.getchannel("A"))
                        encoded = BytesIO()
                        clean.save(encoded, "JPEG", quality=88)
                        return encoded.getvalue(), clean.width, clean.height
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise problem(422, "community_media_invalid_image", "请上传有效的 JPEG、PNG 或静态 WebP 图片。") from exc


def _signed_owner(request: Request) -> UUID:
    owner = account_id(request)
    if owner is None:
        raise problem(403, "community_media_account_required", "请登录账号后上传图片。")
    return owner


def _current_owner(request: Request) -> UUID | None:
    identity = getattr(request.state, "authenticated_owner", None)
    if identity and getattr(request.app.state, "account_access", False):
        return UUID(identity)
    return None


async def _upload_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            size = int(content_length)
            if size <= 0:
                raise ValueError()
        except ValueError as exc:
            raise problem(400, "community_media_empty", "请上传图片。") from exc
        if size > UPLOAD_BYTES:
            raise problem(413, "community_media_too_large", "图片大小最多 8 MB。")
    payload = bytearray()
    try:
        with fail_after(20):
            async for chunk in request.stream():
                if len(payload) + len(chunk) > UPLOAD_BYTES:
                    raise problem(413, "community_media_too_large", "图片大小最多 8 MB。")
                payload.extend(chunk)
    except TimeoutError as exc:
        raise problem(408, "community_media_upload_timeout", "图片上传超时，请重试。") from exc
    if not payload:
        raise problem(400, "community_media_empty", "请上传图片。")
    return bytes(payload)


@router.post("/community/media", status_code=201)
async def upload_media(request: Request, owner: UUID = Depends(_signed_owner), db: AsyncSession = Depends(get_session)):
    from .governance import ensure_can_contribute

    if not uploads_enabled():
        raise problem(403, "community_uploads_disabled", "社区图片上传暂未开放。")
    await ensure_can_contribute(db, request, owner, lock=False)
    await db.rollback()
    storage = private_store()
    if request.headers.get("content-type", "").split(";")[0].strip().lower() not in UPLOAD_TYPES:
        raise problem(415, "community_media_invalid_type", "请上传 JPEG、PNG 或静态 WebP 图片。")
    await request.app.state.auth_service.rate(
        "community-media", request.client.host if request.client else "unknown",
        subject=str(owner), ip_limit=200, subject_limit=20, seconds=86400,
    )
    async with _upload_capacity:
        payload = await _upload_body(request)
        contents, width, height = await to_thread.run_sync(_normalize_image, payload)
        await ensure_can_contribute(db, request, owner, lock=True)
        media_id = uuid4()
        try:
            await to_thread.run_sync(storage.write, media_id, contents)
        except OSError as exc:
            raise problem(503, "community_media_storage_unavailable", "图片存储暂时不可用。") from exc
        db.add(CommunityMedia(id=media_id, owner_id=owner, width=width, height=height, byte_count=len(contents)))
        await db.commit()
    return {"id": media_id, "width": width, "height": height}


def _not_found() -> HTTPException:
    return problem(404, "community_media_not_found", "图片找不到或已下架。")


async def _respond(media: CommunityMedia) -> Response:
    storage = private_store()
    try:
        contents = await to_thread.run_sync(storage.read, media.id, media.byte_count)
    except FileNotFoundError as exc:
        raise _not_found() from exc
    except OSError as exc:
        raise problem(503, "community_media_storage_unavailable", "图片存储暂时不可用。") from exc
    return Response(contents, media_type="image/jpeg", headers=IMAGE_HEADERS)


@router.get("/community/media/{media_id}")
async def read_media(media_id: UUID, request: Request, db: AsyncSession = Depends(get_session)):
    if not getattr(request.app.state, "account_access", False):
        raise _not_found()
    media = await db.get(CommunityMedia, media_id)
    if media is None:
        raise _not_found()
    if media.post_id is None:
        owner = _current_owner(request)
        if owner is None or media.owner_id != owner or media.created_at < datetime.now(UTC) - DRAFT_AGE:
            raise _not_found()
    else:
        query = select(CommunityPost).where(CommunityPost.id == media.post_id, CommunityPost.status == "published")
        if not getattr(request.app.state, "account_access", False):
            query = query.where(CommunityPost.owner_id.is_(None))
        post = await db.scalar(query.with_for_update(read=True))
        if post is None or str(media.id) not in post.media_ids:
            raise _not_found()
    return await _respond(media)


@router.get("/admin/community/media/{media_id}")
async def read_evidence(media_id: UUID, staff: UUID = Depends(require_staff), db: AsyncSession = Depends(get_session)):
    media = await db.get(CommunityMedia, media_id)
    if media is None or media.post_id is None:
        raise _not_found()
    post = await db.get(CommunityPost, media.post_id)
    if post is None or post.owner_id == staff:
        raise _not_found()
    current_review = post.status in ("published", "hidden") and str(media.id) in post.media_ids
    if not current_review:
        evidence = await db.scalar(
            select(CommunityReport.id).join(
                CommunityPostRevision,
                (CommunityPostRevision.post_id == CommunityReport.post_id)
                & (CommunityPostRevision.revision == CommunityReport.revision),
            ).where(
                CommunityReport.post_id == post.id,
                cast(CommunityPostRevision.snapshot, JSONB).contains({"media_ids": [str(media.id)]}),
            ).limit(1),
        )
        if evidence is None:
            raise _not_found()
    return await _respond(media)


@router.delete("/community/media/{media_id}", status_code=204)
async def discard_upload(media_id: UUID, owner: UUID = Depends(_signed_owner), db: AsyncSession = Depends(get_session)):
    media = await db.scalar(select(CommunityMedia).where(
        CommunityMedia.id == media_id, CommunityMedia.owner_id == owner, CommunityMedia.post_id.is_(None),
    ).with_for_update())
    if media is None:
        raise _not_found()
    storage = private_store()
    await db.delete(media)
    await db.commit()
    await _remove_files(storage, [media_id])
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


async def validate_attachments(db: AsyncSession, owner: UUID, media_ids: list[UUID] | list[str], post_id: UUID | None = None):
    """Validate and lock staged/retained images for one authored post."""
    if not media_ids:
        return []
    try:
        ids = [UUID(str(media_id)) for media_id in media_ids]
    except ValueError as exc:
        raise problem(422, "community_media_attachment_invalid", "图片编号无效，请重新上传。") from exc
    if len(ids) > MAX_IMAGES or len(set(ids)) != len(ids):
        raise problem(422, "community_media_attachment_count", "每篇分享最多使用 4 张不同的图片。")
    storage = private_store()
    images = (await db.scalars(select(CommunityMedia).where(
        CommunityMedia.id.in_(ids), CommunityMedia.owner_id == owner,
    ).order_by(CommunityMedia.id).with_for_update())).all()
    cutoff = datetime.now(UTC) - DRAFT_AGE
    if len(images) != len(ids) or any(
        image.post_id not in (None, post_id)
        or (image.post_id is None and image.created_at < cutoff)
        or not storage.path(image.id).is_file()
        or storage.path(image.id).is_symlink()
        for image in images
    ):
        raise problem(422, "community_media_attachment_invalid", "部分图片已过期、属于另一篇分享或不可用，请重新上传。")
    return images


async def attach_media(db: AsyncSession, owner: UUID, media_ids: list[UUID] | list[str], post_id: UUID):
    images = await validate_attachments(db, owner, media_ids, post_id)
    for image in images:
        image.post_id = post_id
        image.retired_at = None


async def expire_account_uploads(db: AsyncSession, owner: UUID):
    """Close an account's image access while preserving case-linked evidence."""
    now = datetime.now(UTC)
    await db.execute(update(CommunityMedia).where(CommunityMedia.owner_id == owner).values(
        owner_id=None,
        created_at=case(
            (CommunityMedia.post_id.is_(None), now - DRAFT_AGE),
            else_=CommunityMedia.created_at,
        ),
    ))


async def _remove_files(storage: PrivateMediaStore, media_ids: list[UUID]):
    for media_id in media_ids:
        try:
            await to_thread.run_sync(storage.delete, media_id)
        except OSError:
            logger.warning("Could not remove a discarded community image")


async def cleanup_staged_media(storage: PrivateMediaStore, *, now: datetime | None = None) -> int:
    """Forget expired draft images and remove their content from the private store."""
    cutoff = (now or datetime.now(UTC)) - DRAFT_AGE
    async with session_factory.begin() as db:
        stale = (await db.scalars(
            select(CommunityMedia).where(CommunityMedia.post_id.is_(None), CommunityMedia.created_at <= cutoff)
            .order_by(CommunityMedia.created_at).limit(500).with_for_update(skip_locked=True),
        )).all()
        retired = [image.id for image in stale]
        for image in stale:
            await db.delete(image)
    await _remove_files(storage, retired)
    return len(retired)


async def cleanup_orphaned_media(storage: PrivateMediaStore):
    older_files = await to_thread.run_sync(storage.old_files, datetime.now(UTC) - DRAFT_AGE)
    for start in range(0, len(older_files), 500):
        candidates = older_files[start:start + 500]
        async with session_factory() as db:
            recorded = set((await db.scalars(select(CommunityMedia.id).where(CommunityMedia.id.in_(candidates)))).all())
        await _remove_files(storage, [candidate for candidate in candidates if candidate not in recorded])


async def cleanup_retired_media(storage: PrivateMediaStore, *, now: datetime | None = None) -> int:
    """Age removed images out while preserving current and reported versions."""
    now = now or datetime.now(UTC)
    image_id = cast(CommunityMedia.id, String)
    current = select(CommunityPost.id).where(
        CommunityPost.id == CommunityMedia.post_id,
        CommunityPost.status.in_(("published", "hidden")),
        func.jsonb_exists(cast(CommunityPost.media_ids, JSONB), image_id),
    ).correlate(CommunityMedia).exists()
    evidence = select(CommunityReport.id).join(
        CommunityPostRevision,
        (CommunityPostRevision.post_id == CommunityReport.post_id)
        & (CommunityPostRevision.revision == CommunityReport.revision),
    ).where(
        CommunityReport.post_id == CommunityMedia.post_id,
        func.jsonb_exists(cast(CommunityPostRevision.snapshot, JSONB)["media_ids"], image_id),
    ).correlate(CommunityMedia).exists()

    async with session_factory.begin() as db:
        unlinked = (await db.scalars(select(CommunityMedia).where(
            CommunityMedia.post_id.is_not(None), CommunityMedia.retired_at.is_(None), ~current,
        ).order_by(CommunityMedia.created_at).limit(500).with_for_update(skip_locked=True))).all()
        for image in unlinked:
            image.retired_at = now
        removable = (await db.scalars(select(CommunityMedia).where(
            CommunityMedia.post_id.is_not(None), CommunityMedia.retired_at <= now - RETIRED_AGE,
            ~current, ~evidence,
        ).order_by(CommunityMedia.retired_at).limit(500).with_for_update(skip_locked=True))).all()
        completed = [image.id for image in removable]
        for image in removable:
            await db.delete(image)
    await _remove_files(storage, completed)
    return len(completed)


async def media_janitor():
    if not get_settings().community_media_dir:
        return
    until_reconcile = 0
    while True:
        try:
            storage = private_store()
            await cleanup_staged_media(storage)
            await cleanup_retired_media(storage)
            if until_reconcile == 0:
                await cleanup_orphaned_media(storage)
                until_reconcile = 96
            until_reconcile -= 1
        except Exception as exc:
            logger.warning("Community image cleanup will retry (%s)", type(exc).__name__)
        await asyncio.sleep(15 * 60)
