"""Keep original expense evidence when an entry is voided."""
from alembic import op
import sqlalchemy as sa

revision = '20261107_0041'
down_revision = '20261107_0040'
branch_labels = depends_on = None


def upgrade():
    op.add_column('expenses', sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('expenses', sa.Column('void_reason', sa.String(500), nullable=True))


def downgrade():
    op.drop_column('expenses', 'void_reason')
    op.drop_column('expenses', 'voided_at')
