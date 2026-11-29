"""Add distinct community staff grants and a session-bound second factor."""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0048"
down_revision = "20261126_0047"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_auth_environment_mode", "auth_environment", type_="check")
    op.create_check_constraint("ck_auth_environment_mode", "auth_environment", "mode IN ('public_demo', 'isolated_test', 'production')")
    op.create_table(
        "auth_staff_grants",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(24), primary_key=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('community_moderator', 'system_admin')", name="ck_auth_staff_grant_role"),
    )
    op.create_table(
        "auth_staff_factors",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("seed_nonce", sa.String(43), nullable=False),
        sa.Column("last_counter", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "auth_staff_checks",
        sa.Column("session_digest", sa.String(64), sa.ForeignKey("auth_sessions.token_digest", ondelete="CASCADE"), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "auth_staff_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("role", sa.String(24)),
        sa.Column("reason", sa.String(240), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_staff_events_recent", "auth_staff_events", ["occurred_at", "id"])
    op.execute("""
        CREATE FUNCTION auth_staff_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Staff audit events can only be appended';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER auth_staff_events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE
        ON auth_staff_events FOR EACH STATEMENT EXECUTE FUNCTION auth_staff_events_append_only()
    """)


def downgrade():
    op.drop_table("auth_staff_events")
    op.execute("DROP FUNCTION auth_staff_events_append_only()")
    op.drop_table("auth_staff_checks")
    op.drop_table("auth_staff_factors")
    op.drop_table("auth_staff_grants")
    op.drop_constraint("ck_auth_environment_mode", "auth_environment", type_="check")
    op.create_check_constraint("ck_auth_environment_mode", "auth_environment", "mode IN ('public_demo', 'isolated_test')")
