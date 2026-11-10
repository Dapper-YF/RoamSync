"""Nullable per-day availability; existing trips inherit global preferences."""
from alembic import op
import sqlalchemy as sa

revision = '20261107_0040'
down_revision = '20261026_0039'
branch_labels = depends_on = None


def upgrade():
    op.add_column('day_plans', sa.Column('available_start_time', sa.Time(), nullable=True))
    op.add_column('day_plans', sa.Column('available_end_time', sa.Time(), nullable=True))
    op.create_check_constraint('ck_day_plans_available_window', 'day_plans',
        '(available_start_time IS NULL AND available_end_time IS NULL) OR '
        '(available_start_time IS NOT NULL AND available_end_time IS NOT NULL '
        'AND available_end_time > available_start_time)')


def downgrade():
    op.drop_constraint('ck_day_plans_available_window', 'day_plans', type_='check')
    op.drop_column('day_plans', 'available_end_time')
    op.drop_column('day_plans', 'available_start_time')
