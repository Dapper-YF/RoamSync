from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class ProactiveTripState(Base):
    __tablename__ = "proactive_trip_states"
    __table_args__ = (CheckConstraint("policy IN ('suggest','low_risk_auto')", name="ck_proactive_policy"),)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(200))
    policy: Mapped[str] = mapped_column(String(24), default="suggest", server_default="suggest")
    policy_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_check_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    lease_token: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    check_status: Mapped[str] = mapped_column(String(32), default="not_checked", server_default="not_checked")
    check_message: Mapped[str] = mapped_column(String(240), default="", server_default="")


class TripUpdate(Base):
    __tablename__ = "trip_updates"
    __table_args__ = (UniqueConstraint("trip_id", "fingerprint", name="uq_trip_updates_condition"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[str] = mapped_column(String(200))
    base_trip_version: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(24))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="suggested")
    reason: Mapped[str] = mapped_column(String(1000))
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    affected: Mapped[list] = mapped_column(JSON, default=list)
    planning_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("planning_runs.id", ondelete="SET NULL"), nullable=True)
    accepted_revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("plan_revisions.id", ondelete="SET NULL"), nullable=True)
    accepted_trip_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    auto_blockers: Mapped[list] = mapped_column(JSON, default=list)
    authorization: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProactiveCheck(Base):
    __tablename__ = "proactive_checks"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


