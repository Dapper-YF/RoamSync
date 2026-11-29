import hashlib
import hmac
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from anyio import CapacityLimiter, to_thread
from sqlalchemy import case, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.config import AuthConfig
from app.auth.credentials import HASHER, Channel, Kind, error, normalize_password, validate_new_password, verify_password
from app.auth.models import AuthAccount, AuthChallenge, AuthEnvironment, AuthRateBucket, AuthSession
from app.database import session_factory

ABSOLUTE_AGE = timedelta(days=30)
IDLE_AGE = timedelta(minutes=15)
PASSWORD_AGE = timedelta(days=90)
LOCK_AGE = timedelta(minutes=10)
FAILED_LOGIN_LIMIT = 5
CHALLENGE_AGE = timedelta(minutes=10)
TEST_REGISTRATION_CODE = "111111"
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
# Similar work for missing accounts, without keeping a password that can be used for any account.
DUMMY_PASSWORD_HASH = HASHER.hash(secrets.token_urlsafe(32))
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Identity:
    account: AuthAccount
    channel: str
    digest: str
    expires_at: datetime
    csrf_token: str | None = None


class AuthService:
    def __init__(self, config: AuthConfig, sessions=session_factory, now=None, reset_delivery=None, registration_delivery=None):
        self.config = config
        self.sessions = sessions
        self.now = now or (lambda: datetime.now(UTC))
        self.reset_delivery = reset_delivery
        self.registration_delivery = registration_delivery
        self.secret_work = CapacityLimiter(4)
        self.environment_ready = False

    def digest(self, purpose: str, value: str) -> str:
        return hmac.new(self.config.secret, f"{purpose}\0{value}".encode(), hashlib.sha256).hexdigest()

    def identifier_digest(self, kind: Kind, identifier: str) -> str:
        return self.digest("identifier", f"{kind}:{identifier}")

    async def ensure_environment(self):
        if self.environment_ready:
            return
        async with self.sessions() as db:
            db_name = await db.scalar(text("SELECT current_database()"))
            if not self.config.allows_database(db_name):
                mode = "account" if self.config.production else "test"
                raise RuntimeError(f"The configured database is outside the selected {mode} mode")
            marker = await db.get(AuthEnvironment, 1)
            if marker is None or marker.mode != self.config.mode or marker.database_name != db_name:
                raise RuntimeError("The account database marker is missing or does not match the configured mode")
            self.environment_ready = True

    async def password_hash(self, password: str) -> str:
        return await to_thread.run_sync(HASHER.hash, password, limiter=self.secret_work)

    async def matches_password(self, encoded: str, password: str) -> bool:
        return await to_thread.run_sync(verify_password, encoded, normalize_password(password), limiter=self.secret_work)

    async def rate(self, scope: str, ip: str, *, subject: str, ip_limit: int, subject_limit: int, seconds: int):
        now = self.now()
        cutoff = now - timedelta(seconds=seconds)
        accepted = True
        buckets = sorted([
            (self.digest("rate", f"{scope}:ip:{ip}"), ip_limit),
            (self.digest("rate", f"{scope}:subject:{subject}"), subject_limit),
        ])
        async with self.sessions.begin() as db:
            for key, limit in buckets:
                bucket = insert(AuthRateBucket).values(key=key, count=1, started_at=now)
                current_window = AuthRateBucket.started_at > cutoff
                count = await db.scalar(bucket.on_conflict_do_update(
                    index_elements=[AuthRateBucket.key],
                    set_={
                        "count": case((current_window, AuthRateBucket.count + 1), else_=1),
                        "started_at": case((current_window, AuthRateBucket.started_at), else_=now),
                    },
                    where=or_(~current_window, AuthRateBucket.count < limit),
                ).returning(AuthRateBucket.count))
                accepted = accepted and count is not None and count <= limit
        if not accepted:
            exc = error(429, "auth_rate_limit", "操作太频繁，请稍后再试。")
            exc.headers = {"Retry-After": str(seconds)}
            raise exc

    def new_challenge(self, purpose: str, identifier_digest: str, value: str, now: datetime) -> AuthChallenge:
        identifier = uuid4()
        return AuthChallenge(
            id=identifier,
            purpose=purpose,
            identifier_digest=identifier_digest,
            secret_digest=self.digest(f"{purpose}:{identifier}", value),
            remaining_attempts=5,
            expires_at=now + CHALLENGE_AGE,
        )

    async def registration_challenge(self, kind: Kind, identifier: str, ip: str) -> AuthChallenge:
        if not self.config.registration_enabled:
            raise error(503, "registration_paused", "注册暂时关闭。")
        self._validate_kind(kind)
        subject = self.identifier_digest(kind, identifier)
        await self.rate("challenge", ip, subject=subject, ip_limit=25, subject_limit=6, seconds=600)
        code = TEST_REGISTRATION_CODE
        if self.config.production:
            if self.registration_delivery is None:
                raise error(503, "verification_unavailable", "验证码投递暂不可用，请稍后重试。")
            code = f"{secrets.randbelow(999_999):06d}"
            if int(code) >= int(TEST_REGISTRATION_CODE):
                code = f"{int(code) + 1:06d}"
        challenge = self.new_challenge("register", subject, code, self.now())
        async with self.sessions.begin() as db:
            db.add(challenge)
        if self.config.production:
            try:
                await self.registration_delivery(kind, identifier, code)
            except OSError:
                log.warning("Registration email delivery failed")
                async with self.sessions.begin() as db:
                    await db.execute(update(AuthChallenge).where(AuthChallenge.id == challenge.id).values(consumed_at=self.now()))
                raise error(503, "verification_unavailable", "验证码投递暂不可用，请稍后重试。") from None
        return challenge

    def _validate_kind(self, kind: Kind):
        if self.config.production and kind != "email":
            raise error(422, "unsupported_account_kind", "当前只支持邮箱账号。", "kind")

    def _account_conditions(self):
        if self.config.production:
            return (AuthAccount.test_account.is_(False), AuthAccount.verified.is_(True), AuthAccount.kind == "email")
        return (AuthAccount.test_account.is_(True),)

    async def check_challenge(
        self, db: AsyncSession, *, challenge_id: UUID, purpose: str, identifier_digest: str,
        value: str, now: datetime,
    ) -> AuthChallenge | None:
        challenge = await db.scalar(select(AuthChallenge).where(AuthChallenge.id == challenge_id).with_for_update())
        if (
            challenge is None or challenge.purpose != purpose or challenge.consumed_at is not None
            or challenge.expires_at <= now or challenge.remaining_attempts <= 0
            or not secrets.compare_digest(challenge.identifier_digest, identifier_digest)
        ):
            return None
        if not secrets.compare_digest(challenge.secret_digest, self.digest(f"{purpose}:{challenge.id}", value)):
            challenge.remaining_attempts -= 1
            return None
        challenge.consumed_at = now
        return challenge

    async def issue_session(
        self, db: AsyncSession, account_id: UUID, channel: Channel, now: datetime, replace: Identity | None,
    ) -> str:
        token = secrets.token_urlsafe(32)
        if replace and replace.channel == channel:
            await db.execute(delete(AuthSession).where(AuthSession.token_digest == replace.digest))
        db.add(AuthSession(
            token_digest=self.digest("session", token),
            channel=channel,
            account_id=account_id,
            last_seen_at=now,
            expires_at=now + ABSOLUTE_AGE,
        ))
        return token

    async def register(
        self, *, kind: Kind, identifier: str, challenge_id: UUID, code: str, password: str,
        channel: Channel, ip: str, replace: Identity | None,
    ) -> tuple[AuthAccount, str]:
        if not self.config.registration_enabled:
            raise error(503, "registration_paused", "注册暂时关闭。")
        self._validate_kind(kind)
        subject = self.identifier_digest(kind, identifier)
        await self.rate("register", ip, subject=subject, ip_limit=30, subject_limit=12, seconds=600)
        async with self.sessions.begin() as db:
            now = self.now()
            valid = await self.check_challenge(
                db, challenge_id=challenge_id, purpose="register", identifier_digest=subject, value=code, now=now,
            )
            if valid is not None:
                encoded = await self.password_hash(password)
                account_id = await db.scalar(insert(AuthAccount).values(
                    id=uuid4(), kind=kind, identifier=identifier, password_hash=encoded,
                    verified=self.config.production, test_account=not self.config.production, created_at=now, terms_accepted_at=now,
                    password_changed_at=now,
                ).on_conflict_do_nothing(index_elements=[
                    AuthAccount.kind, AuthAccount.identifier,
                ]).returning(AuthAccount.id))
                if account_id is not None:
                    account = await db.get(AuthAccount, account_id)
                    return account, await self.issue_session(db, account_id, channel, now, replace)
        if valid is None:
            raise error(422, "invalid_challenge", "验证码无效或已过期，请重新获取。", "code")
        raise error(409, "registration_unavailable", "无法完成注册。请尝试登录，或使用其他账号。")

    async def login(
        self, kind: Kind, identifier: str, password: str, channel: Channel, ip: str, replace: Identity | None,
    ) -> tuple[AuthAccount, str]:
        return await self.authenticate(kind, identifier, password, channel, ip, replace)

    async def authenticate(
        self, kind: Kind, identifier: str, password: str, channel: Channel, ip: str,
        replace: Identity | None, *, new_password: str | None = None,
    ) -> tuple[AuthAccount, str]:
        self._validate_kind(kind)
        await self.rate(
            "login", ip, subject=self.identifier_digest(kind, identifier), ip_limit=40, subject_limit=12, seconds=300,
        )
        failure = error(401, "invalid_credentials", "账号或密码不正确。")
        async with self.sessions.begin() as db:
            account = await db.scalar(select(AuthAccount).where(
                AuthAccount.kind == kind, AuthAccount.identifier == identifier,
            ).with_for_update())
            now = self.now()
            encoded = account.password_hash if account else DUMMY_PASSWORD_HASH
            matches = await self.matches_password(encoded, password)
            if account is None or not self.config.eligible_account(account):
                raise failure
            if account.locked_until is not None and account.locked_until > now:
                raise error(423, "account_locked", "登录失败次数过多，账号暂时锁定。")
            if account.locked_until is not None:
                account.locked_until = None
                account.failed_login_count = 0
            if not matches:
                account.failed_login_count += 1
                if account.failed_login_count >= FAILED_LOGIN_LIMIT:
                    account.locked_until = now + LOCK_AGE
                    failure = error(423, "account_locked", "连续输错 5 次，账号已锁定 10 分钟。")
            else:
                account.failed_login_count = 0
                if new_password is not None:
                    new_password = validate_new_password(new_password, identifier, "new_password")
                    if normalize_password(password) == new_password:
                        raise error(422, "password_unchanged", "新密码须与当前密码不同。", "new_password")
                    account.password_hash = await self.password_hash(new_password)
                    account.password_changed_at = now
                    await db.execute(delete(AuthSession).where(AuthSession.account_id == account.id))
                elif (account.password_changed_at or account.created_at) <= now - PASSWORD_AGE:
                    failure = error(403, "password_expired", "密码已满 90 天，请设置新密码再登录。")
                elif await to_thread.run_sync(HASHER.check_needs_rehash, encoded, limiter=self.secret_work):
                    account.password_hash = await self.password_hash(normalize_password(password))
                if failure.status_code != 403:
                    return account, await self.issue_session(db, account.id, channel, now, replace)
        raise failure

    async def resolve(self, channel: Channel, token: str) -> Identity | None:
        if not TOKEN_PATTERN.fullmatch(token):
            return None
        digest = self.digest("session", token)
        now = self.now()
        idle_cutoff = now - IDLE_AGE
        async with self.sessions.begin() as db:
            row = (await db.execute(select(AuthSession, AuthAccount).join(
                AuthAccount, AuthSession.account_id == AuthAccount.id,
            ).where(
                AuthSession.token_digest == digest, AuthSession.channel == channel, AuthSession.expires_at > now,
                AuthSession.last_seen_at > idle_cutoff,
                func.coalesce(AuthAccount.password_changed_at, AuthAccount.created_at) > now - PASSWORD_AGE,
                *self._account_conditions(),
            ))).one_or_none()
            if row is None:
                return None
            session, account = row
            await db.execute(update(AuthSession).where(
                AuthSession.token_digest == digest, AuthSession.last_seen_at < now,
            ).values(last_seen_at=now))
            return Identity(account, channel, digest, session.expires_at, self.digest("csrf", token) if channel == "web" else None)

    async def revoke(self, digest: str):
        async with self.sessions.begin() as db:
            await db.execute(delete(AuthSession).where(AuthSession.token_digest == digest))

    async def forgot(self, kind: Kind, identifier: str, ip: str, background=None):
        if not self.config.recovery_enabled or self.reset_delivery is None:
            raise error(403, "reset_unavailable", "公网测试账号暂不支持自助找回。")
        self._validate_kind(kind)
        subject = self.identifier_digest(kind, identifier)
        await self.rate("forgot", ip, subject=subject, ip_limit=20, subject_limit=5, seconds=600)
        secret = secrets.token_urlsafe(32)
        challenge = self.new_challenge("reset", subject, secret, self.now())
        async with self.sessions.begin() as db:
            account_id = await db.scalar(select(AuthAccount.id).where(
                AuthAccount.kind == kind, AuthAccount.identifier == identifier, *self._account_conditions(),
            ))
            db.add(challenge)
        if account_id is not None:
            if background is None:
                await self._deliver_reset(kind, identifier, f"{challenge.id}.{secret}")
            else:
                background.add_task(self._deliver_reset, kind, identifier, f"{challenge.id}.{secret}")

    async def _deliver_reset(self, kind: Kind, identifier: str, token: str):
        try:
            await self.reset_delivery(kind, identifier, token)
        except OSError:
            log.warning("Password reset email delivery failed")

    async def reset(self, kind: Kind, identifier: str, challenge_id: UUID, secret: str, password: str, ip: str):
        if not self.config.recovery_enabled or self.reset_delivery is None:
            raise error(403, "reset_unavailable", "公网测试账号暂不支持自助找回。")
        self._validate_kind(kind)
        subject = self.identifier_digest(kind, identifier)
        await self.rate("reset", ip, subject=subject, ip_limit=20, subject_limit=5, seconds=600)
        async with self.sessions.begin() as db:
            # Lock the account before consuming the challenge or issuing/revoking a session. Login uses the same lock.
            account = await db.scalar(select(AuthAccount).where(
                AuthAccount.kind == kind, AuthAccount.identifier == identifier, *self._account_conditions(),
            ).with_for_update())
            if account is not None:
                now = self.now()
                challenge = await self.check_challenge(
                    db, challenge_id=challenge_id, purpose="reset", identifier_digest=subject, value=secret, now=now,
                )
                if challenge is not None:
                    account.password_hash = await self.password_hash(password)
                    account.password_changed_at = now
                    account.failed_login_count = 0
                    account.locked_until = None
                    await db.execute(update(AuthChallenge).where(
                        AuthChallenge.identifier_digest == subject, AuthChallenge.purpose == "reset",
                        AuthChallenge.consumed_at.is_(None),
                    ).values(consumed_at=now))
                    await db.execute(delete(AuthSession).where(AuthSession.account_id == account.id))
                    return
        raise error(422, "invalid_reset", "重置凭据无效或已过期。", "token")
