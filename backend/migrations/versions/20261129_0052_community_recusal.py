"""Retain non-public reviewer recusal keys on active report evidence."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0052"
down_revision = "20261129_0051"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("community_reports", sa.Column("recusal_key", sa.String(64)))
    op.execute("""UPDATE community_reports
                  SET recusal_key = encode(sha256(convert_to('community-case:' || reporter_id::text, 'UTF8')), 'hex')
                  WHERE reporter_id IS NOT NULL""")


def downgrade():
    op.drop_column("community_reports", "recusal_key")
