from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CommunityPost(Base):
    __tablename__ = "community_posts"
    __table_args__ = (
        Index("ix_community_posts_feed", "published_at", "id"),
        Index("ix_community_posts_status_feed", "status", "published_at", "id"),
        CheckConstraint("status IN ('published', 'hidden', 'withdrawn')", name="ck_community_post_status"),
        CheckConstraint("avatar BETWEEN 0 AND 2", name="ck_community_post_avatar"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(30))
    avatar: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    city: Mapped[str] = mapped_column(String(100))
    cover: Mapped[str | None] = mapped_column(String(120))
    stops: Mapped[list[dict]] = mapped_column(JSON)
    media_ids: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    status: Mapped[str] = mapped_column(String(12), default="published", server_default="published")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommunityBookmark(Base):
    __tablename__ = "community_bookmarks"

    owner_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[UUID] = mapped_column(ForeignKey("community_posts.id", ondelete="CASCADE"), primary_key=True, index=True)


class CommunityImport(Base):
    __tablename__ = "community_imports"

    owner_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)


class CommunityRelease(Base):
    __tablename__ = "community_release"
    __table_args__ = (CheckConstraint("id = 1", name="ck_community_release_singleton"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    read_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class CommunityProfile(Base):
    __tablename__ = "community_profiles"
    __table_args__ = (CheckConstraint("avatar BETWEEN 0 AND 2", name="ck_community_avatar"),)

    owner_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True)
    nickname: Mapped[str] = mapped_column(String(30), default="", server_default="")
    avatar: Mapped[int] = mapped_column(default=0, server_default="0")
    restricted_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    restriction_reason: Mapped[str | None] = mapped_column(String(500))
    restriction_action_id: Mapped[UUID | None]


class CommunityPostRevision(Base):
    __tablename__ = "community_post_revisions"

    post_id: Mapped[UUID] = mapped_column(ForeignKey("community_posts.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommunityPublish(Base):
    __tablename__ = "community_publishes"

    owner_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    post_id: Mapped[UUID]


class CommunityCase(Base):
    __tablename__ = "community_cases"
    __table_args__ = (Index("ix_community_cases_queue", "status", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    post_id: Mapped[UUID] = mapped_column(ForeignKey("community_posts.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="open")
    version: Mapped[int] = mapped_column(default=1)
    resolution: Mapped[str | None] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommunityReport(Base):
    __tablename__ = "community_reports"
    __table_args__ = (UniqueConstraint("reporter_id", "post_id", "revision", name="uq_community_report_revision"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("community_cases.id", ondelete="CASCADE"), index=True)
    post_id: Mapped[UUID] = mapped_column(ForeignKey("community_posts.id", ondelete="RESTRICT"), index=True)
    reporter_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id", ondelete="SET NULL"), index=True)
    recusal_key: Mapped[str | None] = mapped_column(String(64))
    revision: Mapped[int]
    category: Mapped[str] = mapped_column(String(16))
    description: Mapped[str] = mapped_column(String(800))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommunityAudit(Base):
    __tablename__ = "community_audit"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID]
    target_id: Mapped[UUID | None]
    subject_id: Mapped[UUID | None] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(500))
    before: Mapped[str] = mapped_column(String(100))
    after: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class CommunityNotice(Base):
    __tablename__ = "community_notices"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("auth_accounts.id", ondelete="CASCADE"), index=True)
    action_id: Mapped[UUID | None]
    title: Mapped[str] = mapped_column(String(100))
    message: Mapped[str] = mapped_column(String(600))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommunityAppeal(Base):
    __tablename__ = "community_appeals"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    action_id: Mapped[UUID] = mapped_column(ForeignKey("community_audit.id", ondelete="CASCADE"), unique=True)
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_accounts.id", ondelete="SET NULL"), index=True)
    reason: Mapped[str] = mapped_column(String(800))
    status: Mapped[str] = mapped_column(String(16), default="open")
    version: Mapped[int] = mapped_column(default=1)
    resolution: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
