"""Retain account ownership of saved intentions when a conversation is removed."""

from alembic import op
import sqlalchemy as sa

revision = "20261119_0046"
down_revision = "20261119_0045"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("saved_intentions", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.execute("""
        UPDATE saved_intentions AS saved
        SET owner_id = conversation.owner_id
        FROM assistant_sessions AS conversation
        WHERE saved.scope_session_id = conversation.id AND conversation.owner_id IS NOT NULL
    """)
    op.create_index("ix_saved_intentions_owner_id", "saved_intentions", ["owner_id"])
    op.create_foreign_key("fk_saved_intentions_account_owner", "saved_intentions",
                          "auth_accounts", ["owner_id"], ["id"])


def downgrade():
    op.drop_constraint("fk_saved_intentions_account_owner", "saved_intentions", type_="foreignkey")
    op.drop_index("ix_saved_intentions_owner_id", table_name="saved_intentions")
    op.drop_column("saved_intentions", "owner_id")
