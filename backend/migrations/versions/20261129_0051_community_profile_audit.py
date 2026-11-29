"""Version the public community avatar and protect recent audit records."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0051"
down_revision = "20261129_0050"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("community_posts", sa.Column("avatar", sa.SmallInteger(), nullable=False, server_default="0"))
    op.create_check_constraint("ck_community_post_avatar", "community_posts", "avatar BETWEEN 0 AND 2")
    op.execute("""
        CREATE FUNCTION community_guard_audit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' OR OLD.created_at > now() - interval '180 days' THEN
                RAISE EXCEPTION 'Community audit records cannot be rewritten';
            END IF;
            RETURN OLD;
        END
        $$;
        CREATE TRIGGER community_guard_audit_record
        BEFORE UPDATE OR DELETE ON community_audit
        FOR EACH ROW EXECUTE FUNCTION community_guard_audit();
    """)


def downgrade():
    op.execute("DROP TRIGGER community_guard_audit_record ON community_audit")
    op.execute("DROP FUNCTION community_guard_audit()")
    op.drop_constraint("ck_community_post_avatar", "community_posts", type_="check")
    op.drop_column("community_posts", "avatar")
