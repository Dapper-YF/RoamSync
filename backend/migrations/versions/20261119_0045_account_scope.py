"""Separate account-owned trips and conversations from legacy local data."""

from alembic import op
import sqlalchemy as sa

revision = "20261119_0045"
down_revision = "20261119_0044"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("trips", "assistant_sessions"):
        op.add_column(table, sa.Column("owner_id", sa.Uuid(), nullable=True))
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])
        op.create_foreign_key(f"fk_{table}_account_owner", table, "auth_accounts", ["owner_id"], ["id"])


def downgrade():
    for table in ("assistant_sessions", "trips"):
        op.drop_constraint(f"fk_{table}_account_owner", table, type_="foreignkey")
        op.drop_index(f"ix_{table}_owner_id", table_name=table)
        op.drop_column(table, "owner_id")
