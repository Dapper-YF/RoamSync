"""Add private community image metadata."""

from alembic import op
import sqlalchemy as sa


revision = "20261129_0050"
down_revision = "20261129_0049"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "community_media",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="SET NULL")),
        sa.Column("post_id", sa.Uuid(), sa.ForeignKey("community_posts.id", ondelete="SET NULL")),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("width > 0 AND height > 0 AND byte_count > 0", name="ck_community_media_dimensions"),
    )
    op.create_index("ix_community_media_owner_id", "community_media", ["owner_id"])
    op.create_index("ix_community_media_pending", "community_media", ["post_id", "created_at"])
    op.create_index("ix_community_media_retired_at", "community_media", ["retired_at"])


def downgrade():
    op.drop_index("ix_community_media_retired_at", table_name="community_media")
    op.drop_index("ix_community_media_pending", table_name="community_media")
    op.drop_index("ix_community_media_owner_id", table_name="community_media")
    op.drop_table("community_media")
