from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.database import Base


class AuthEnvironment(Base):
    __tablename__ = "auth_environment"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_auth_environment_singleton"),
        CheckConstraint("mode IN ('public_demo', 'isolated_test', 'production')", name="ck_auth_environment_mode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    mode: Mapped[str] = mapped_column(String(20))
    database_name: Mapped[str] = mapped_column(String(63))


class AuthAccount(Base):
    __tablename__ = "auth_accounts"
    __table_args__ = (
        CheckConstraint("kind IN ('email', 'phone')", name="ck_auth_accounts_kind"),
        UniqueConstraint("kind", "identifier", name="uq_auth_account_identifier"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(10))
    identifier: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    test_account: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    terms_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (CheckConstraint("channel IN ('web', 'mobile')", name="ck_auth_sessions_channel"),)

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(10))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AuthChallenge(Base):
    __tablename__ = "auth_challenges"
    __table_args__ = (
        CheckConstraint("purpose IN ('register', 'reset')", name="ck_auth_challenges_purpose"),
        CheckConstraint("remaining_attempts BETWEEN 0 AND 5", name="ck_auth_challenges_attempts"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    purpose: Mapped[str] = mapped_column(String(10))
    identifier_digest: Mapped[str] = mapped_column(String(64))
    secret_digest: Mapped[str] = mapped_column(String(64))
    remaining_attempts: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthRateBucket(Base):
    __tablename__ = "auth_rate_buckets"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AuthStaffGrant(Base):
    __tablename__ = "auth_staff_grants"
    __table_args__ = (
        CheckConstraint("role IN ('community_moderator', 'system_admin')", name="ck_auth_staff_grant_role"),
    )

    account_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(24), primary_key=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuthStaffFactor(Base):
    __tablename__ = "auth_staff_factors"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True)
    seed_nonce: Mapped[str] = mapped_column(String(43))
    last_counter: Mapped[int] = mapped_column(BigInteger)


class AuthStaffCheck(Base):
    __tablename__ = "auth_staff_checks"

    session_digest: Mapped[str] = mapped_column(ForeignKey("auth_sessions.token_digest", ondelete="CASCADE"), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuthStaffEvent(Base):
    __tablename__ = "auth_staff_events"
    __table_args__ = (Index("ix_auth_staff_events_recent", "occurred_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None]
    account_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(String(24))
    role: Mapped[str | None] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(String(240))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
