from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CommunityMedia(Base):
    __tablename__ = "community_media"
    __table_args__ = (
        CheckConstraint("width > 0 AND height > 0 AND byte_count > 0", name="ck_community_media_dimensions"),
        Index("ix_community_media_pending", "post_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("auth_accounts.id", ondelete="SET NULL"), index=True,
    )
    post_id: Mapped[UUID | None] = mapped_column(ForeignKey("community_posts.id", ondelete="SET NULL"))
    width: Mapped[int]
    height: Mapped[int]
    byte_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
