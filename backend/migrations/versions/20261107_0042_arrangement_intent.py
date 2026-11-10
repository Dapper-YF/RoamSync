"""Preserve optional timing intentions without making an Activity schedule."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261107_0042'
down_revision = '20261107_0041'
branch_labels = depends_on = None


def upgrade():
    op.add_column('trip_arrangement_items', sa.Column('intent_metadata', postgresql.JSONB(),
        nullable=False, server_default=sa.text("'{}'::jsonb")))


def downgrade():
    op.drop_column('trip_arrangement_items', 'intent_metadata')
