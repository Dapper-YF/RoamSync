"""Record password age and account lock state."""

import sqlalchemy as sa
from alembic import op

revision = "20261129_0053"
down_revision = "20261129_0052"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("auth_accounts", sa.Column("password_changed_at", sa.DateTime(timezone=True)))
    op.add_column("auth_accounts", sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("auth_accounts", sa.Column("locked_until", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("auth_accounts", "locked_until")
    op.drop_column("auth_accounts", "failed_login_count")
    op.drop_column("auth_accounts", "password_changed_at")
