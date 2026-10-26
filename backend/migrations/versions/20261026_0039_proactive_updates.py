"""Additive proactive checks; existing trips retain suggestion-only defaults."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "20261026_0039"
down_revision = "20261022_0038"
branch_labels = depends_on = None


def upgrade():
    op.create_table("proactive_trip_states",
        sa.Column("trip_id", UUID(as_uuid=True), sa.ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("owner_id", sa.String(200), nullable=False),
        sa.Column("policy", sa.String(24), nullable=False, server_default="suggest"),
        sa.Column("policy_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("authorized_at", sa.DateTime(timezone=True)),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("next_check_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_token", sa.String(40)), sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("check_status", sa.String(32), nullable=False, server_default="not_checked"),
        sa.Column("check_message", sa.String(240), nullable=False, server_default=""),
        sa.CheckConstraint("policy IN ('suggest','low_risk_auto')", name="ck_proactive_policy"))
    op.create_index("ix_proactive_trip_states_next_check_at", "proactive_trip_states", ["next_check_at"])
    op.create_table("trip_updates",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("trip_id", UUID(as_uuid=True), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(200), nullable=False),
        sa.Column("base_trip_version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False), sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False), sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False), sa.Column("affected", sa.JSON(), nullable=False),
        sa.Column("planning_run_id", UUID(as_uuid=True), sa.ForeignKey("planning_runs.id", ondelete="SET NULL")),
        sa.Column("accepted_revision_id", UUID(as_uuid=True), sa.ForeignKey("plan_revisions.id", ondelete="SET NULL")),
        sa.Column("accepted_trip_version", sa.Integer()), sa.Column("auto_blockers", sa.JSON(), nullable=False),
        sa.Column("authorization", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("trip_id", "fingerprint", name="uq_trip_updates_condition"))
    op.create_index("ix_trip_updates_trip_id", "trip_updates", ["trip_id"])
    op.create_table("proactive_checks", sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("trip_id", UUID(as_uuid=True), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False), sa.Column("details", sa.JSON(), nullable=False))
    op.create_index("ix_proactive_checks_trip_id", "proactive_checks", ["trip_id"])


def downgrade():
    op.drop_table("proactive_checks")
    op.drop_table("trip_updates")
    op.drop_table("proactive_trip_states")
