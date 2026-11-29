"""Server-owned staff grants and short-lived, web-session-bound TOTP checks."""
import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import Request
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert

from app.auth.credentials import error
from app.auth.models import AuthAccount, AuthSession, AuthStaffCheck, AuthStaffEvent, AuthStaffFactor, AuthStaffGrant

StaffRole = Literal["community_moderator", "system_admin"]
CHECK_AGE = timedelta(minutes=15)


async def lock_staff_policy(db, *, shared: bool = True):
    # A consistent lock order keeps grants/revocations serialized against
    # in-flight staff writes, including writes in the community transaction.
    sql = "SELECT pg_advisory_xact_lock_shared(1381192781, 481)"
    if not shared:
        sql = "SELECT pg_advisory_xact_lock(1381192781, 481)"
    await db.execute(text(sql))


def web_staff_identity(request: Request):
    current = getattr(request.state, "auth_session", None)
    if current is None:
        raise error(401, "authentication_required", "请先登录。")
    if current.channel != "web":
        raise error(403, "staff_web_only", "请在网页管理后台操作。")
    return current


async def roles_for(db, account_id: UUID) -> list[StaffRole]:
    return list(await db.scalars(select(AuthStaffGrant.role).where(
        AuthStaffGrant.account_id == account_id,
    ).order_by(AuthStaffGrant.role)))


async def check_for(db, session_digest: str, now) -> bool:
    exists = await db.scalar(
        select(AuthStaffCheck.session_digest).join(AuthSession).where(
            AuthStaffCheck.session_digest == session_digest,
            AuthStaffCheck.expires_at > now,
            AuthSession.expires_at > now,
        )
    )
    return exists is not None


async def staff_snapshot(db, current, now) -> dict:
    if current is None or current.channel != "web":
        return {"staff_roles": [], "staff_verified": False}
    roles = await roles_for(db, current.account.id)
    return {"staff_roles": roles, "staff_verified": bool(roles) and await check_for(db, current.digest, now)}


async def _check_staff(db, request: Request, role: StaffRole | None) -> UUID:
    current = web_staff_identity(request)
    roles = await roles_for(db, current.account.id)
    if not roles or role is not None and role not in roles:
        raise error(403, "staff_permission_denied", "你没有这项管理权限。")
    if not await check_for(db, current.digest, request.app.state.auth_service.now()):
        raise error(403, "staff_verification_required", "请先完成管理员二次验证。")
    return current.account.id


async def lock_staff_authorization(db, request: Request, role: StaffRole) -> UUID:
    """Call inside a staff mutation before locking the target write rows."""
    await lock_staff_policy(db)
    return await _check_staff(db, request, role)


async def require_staff(request: Request) -> UUID:
    web_staff_identity(request)
    async with request.app.state.auth_service.sessions() as db:
        return await _check_staff(db, request, "community_moderator")


async def require_system_admin(request: Request) -> UUID:
    web_staff_identity(request)
    async with request.app.state.auth_service.sessions() as db:
        return await _check_staff(db, request, "system_admin")


async def require_any_staff(request: Request) -> UUID:
    web_staff_identity(request)
    async with request.app.state.auth_service.sessions() as db:
        return await _check_staff(db, request, None)


def _seed(config, account_id: UUID, seed_nonce: str) -> bytes:
    # A per-account random nonce allows revocation and rotation without storing
    # an authenticator secret in the database or inventing a key cipher.
    return hmac.digest(config.secret, f"staff-totp\0{account_id}\0{seed_nonce}".encode(), "sha256")[:20]


def _code(seed: bytes, counter: int) -> str:
    message = counter.to_bytes(8, "big")
    digest = hmac.new(seed, message, hashlib.sha1).digest()
    shift = digest[-1] & 0x0F
    number = int.from_bytes(digest[shift:shift + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


async def verify_staff(request: Request, code: str, client_ip: str) -> dict:
    current = web_staff_identity(request)
    service = request.app.state.auth_service
    await service.rate("staff-verify", client_ip, subject=str(current.account.id), ip_limit=30, subject_limit=8, seconds=300)
    async with service.sessions.begin() as db:
        await lock_staff_policy(db)
        if not await roles_for(db, current.account.id):
            raise error(403, "staff_permission_denied", "你没有管理权限。")
        factor = await db.scalar(select(AuthStaffFactor).where(
            AuthStaffFactor.account_id == current.account.id,
        ).with_for_update())
        if factor is None:
            raise error(409, "staff_factor_unavailable", "请联系部署负责人配置二次验证。")
        now = service.now()
        session = await db.scalar(select(AuthSession).where(
            AuthSession.token_digest == current.digest, AuthSession.expires_at > now,
        ).with_for_update())
        if session is None:
            raise error(401, "authentication_required", "请先登录。")
        seed = _seed(service.config, current.account.id, factor.seed_nonce)
        current_counter = int(now.timestamp()) // 30
        counter = next(
            (candidate for candidate in (current_counter, current_counter - 1, current_counter + 1)
             if candidate > factor.last_counter and secrets.compare_digest(code, _code(seed, candidate))),
            None,
        )
        if counter is None:
            raise error(422, "staff_code_invalid", "验证码错误或已经使用，请等待新验证码。", "code")
        factor.last_counter = counter
        expires = min(session.expires_at, now + CHECK_AGE)
        await db.execute(insert(AuthStaffCheck).values(
            session_digest=session.token_digest, expires_at=expires,
        ).on_conflict_do_update(index_elements=[AuthStaffCheck.session_digest], set_={"expires_at": expires}))
        return {"staff_verified": True}


async def invalidate_staff(db, account_id: UUID):
    await db.execute(delete(AuthStaffCheck).where(AuthStaffCheck.session_digest.in_(
        select(AuthSession.token_digest).where(AuthSession.account_id == account_id),
    )))


def _event(db, *, actor, account_id, action, role, reason, now):
    db.add(AuthStaffEvent(actor_id=actor, account_id=account_id, action=action, role=role, reason=reason, occurred_at=now))


async def _eligible_account(db, account_id: UUID, config):
    account = await db.get(AuthAccount, account_id)
    if account is None or not config.eligible_account(account):
        raise error(404, "staff_account_not_found", "找不到可授予权限的账号。")
    return account


async def set_staff_role(request, *, account_id: UUID, role: StaffRole, enabled: bool, reason: str):
    web_staff_identity(request)
    service = request.app.state.auth_service
    async with service.sessions.begin() as db:
        await lock_staff_policy(db, shared=False)
        actor = await _check_staff(db, request, "system_admin")
        await _eligible_account(db, account_id, service.config)
        grant = await db.get(AuthStaffGrant, {"account_id": account_id, "role": role})
        result = {"account_id": account_id, "role": role, "enabled": enabled}
        if bool(grant) == enabled:
            return result
        now = service.now()
        if enabled:
            db.add(AuthStaffGrant(account_id=account_id, role=role, granted_at=now))
        else:
            if role == "system_admin":
                active_count = await db.scalar(select(func.count()).select_from(AuthStaffGrant).join(
                    AuthStaffFactor, AuthStaffFactor.account_id == AuthStaffGrant.account_id,
                ).where(AuthStaffGrant.role == role, AuthStaffGrant.account_id != account_id,
                        AuthStaffFactor.last_counter >= 0))
                if not active_count:
                    raise error(409, "staff_last_admin", "请先为另一位系统管理员配置二次验证。")
            await db.delete(grant)
            if len(await roles_for(db, account_id)) == 0:
                await db.execute(delete(AuthStaffFactor).where(AuthStaffFactor.account_id == account_id))
        await invalidate_staff(db, account_id)
        _event(db, actor=actor, account_id=account_id, action="grant" if enabled else "revoke",
               role=role, reason=reason, now=now)
        return result


async def enroll_staff(service, account_id: UUID, *, bootstrap=False, rotate=False) -> str:
    """Return the one-time enrollment seed to the trusted deployment operator."""
    await service.ensure_environment()
    async with service.sessions.begin() as db:
        await lock_staff_policy(db, shared=False)
        await _eligible_account(db, account_id, service.config)
        factor = await db.get(AuthStaffFactor, account_id)
        if factor is not None and not rotate:
            raise RuntimeError("The staff factor already exists. Use --rotate to replace it.")
        now = service.now()
        if bootstrap:
            existing = await db.scalar(select(AuthStaffGrant.account_id).where(
                AuthStaffGrant.role == "system_admin",
            ).limit(1))
            if existing is not None:
                raise RuntimeError("A system administrator already exists.")
            db.add(AuthStaffGrant(account_id=account_id, role="system_admin", granted_at=now))
        elif not await roles_for(db, account_id):
            raise RuntimeError("Grant the account a staff role first.")
        nonce = secrets.token_urlsafe(32)
        if factor is None:
            db.add(AuthStaffFactor(account_id=account_id, seed_nonce=nonce, last_counter=-1))
        else:
            factor.seed_nonce = nonce
            factor.last_counter = -1
        await invalidate_staff(db, account_id)
        _event(db, actor=None, account_id=account_id, role="system_admin" if bootstrap else None,
               action="bootstrap" if bootstrap else "rotate" if factor else "enroll",
               reason="Deployment operator", now=now)
    return base64.b32encode(_seed(service.config, account_id, nonce)).decode("ascii")
