"""Allow a real current-location leg to the first/next formal activity."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261108_0043'
down_revision = '20261107_0042'
branch_labels = depends_on = None


def upgrade():
    op.alter_column('navigation_sessions', 'from_activity_id', existing_type=postgresql.UUID(), nullable=True)
    op.create_check_constraint('ck_navigation_sessions_current_origin', 'navigation_sessions',
        "from_activity_id IS NOT NULL OR (formal_route_leg_id IS NULL AND observation_source IS NOT DISTINCT FROM 'real_gps')")


def downgrade():
    if op.get_bind().scalar(sa.text('SELECT count(*) FROM navigation_sessions WHERE from_activity_id IS NULL')):
        raise RuntimeError('Cannot downgrade while current-location navigation history exists; restore the pre-migration backup instead.')
    op.drop_constraint('ck_navigation_sessions_current_origin', 'navigation_sessions', type_='check')
    op.alter_column('navigation_sessions', 'from_activity_id', existing_type=postgresql.UUID(), nullable=False)
