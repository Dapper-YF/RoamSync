"""Add installation markers, accounts, sessions and one-use challenges."""
from alembic import op
import sqlalchemy as sa

revision = "20261119_0044"
down_revision = "20261108_0043"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "auth_environment",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("database_name", sa.String(63), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_auth_environment_singleton"),
        sa.CheckConstraint("mode IN ('public_demo', 'isolated_test')", name="ck_auth_environment_mode"),
    )
    op.create_table(
        "auth_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("identifier", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("test_account", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('email', 'phone')", name="ck_auth_accounts_kind"),
        sa.UniqueConstraint("kind", "identifier", name="uq_auth_account_identifier"),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(10), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("channel IN ('web', 'mobile')", name="ck_auth_sessions_channel"),
    )
    op.create_index("ix_auth_sessions_account_id", "auth_sessions", ["account_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])
    op.create_table(
        "auth_challenges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("purpose", sa.String(10), nullable=False),
        sa.Column("identifier_digest", sa.String(64), nullable=False),
        sa.Column("secret_digest", sa.String(64), nullable=False),
        sa.Column("remaining_attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("purpose IN ('register', 'reset')", name="ck_auth_challenges_purpose"),
        sa.CheckConstraint("remaining_attempts BETWEEN 0 AND 5", name="ck_auth_challenges_attempts"),
    )
    op.create_index("ix_auth_challenges_expires_at", "auth_challenges", ["expires_at"])
    op.create_table(
        "auth_rate_buckets",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_rate_buckets_started_at", "auth_rate_buckets", ["started_at"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM auth_accounts)")):
        raise RuntimeError("Account data exists. Use a schema-compatible version or restore a verified backup.")
    for table in ("auth_rate_buckets", "auth_challenges", "auth_sessions", "auth_accounts", "auth_environment"):
        op.drop_table(table)
