"""Add community visibility, moderation and member records."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0049"
down_revision = "20261129_0048"
branch_labels = None
depends_on = None


def identity(name="id"):
    return sa.Column(name, sa.Uuid(), primary_key=True)


def timestamp(name, *, required=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=not required,
                     server_default=sa.func.now() if required else None)


def uuid_col(name, target=None, *, nullable=False, primary_key=False, ondelete=None):
    refs = (sa.ForeignKey(target, ondelete=ondelete),) if target else ()
    return sa.Column(name, sa.Uuid(), *refs, nullable=nullable, primary_key=primary_key)


def varchar(name, length, *, nullable=False, default=None):
    return sa.Column(name, sa.String(length), nullable=nullable, server_default=default)


def upgrade():
    op.add_column("community_posts", varchar("status", 12, default="published"))
    op.add_column("community_posts", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("community_posts", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("community_posts", sa.Column("media_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("community_posts", timestamp("retired_at"))
    op.create_check_constraint("ck_community_post_status", "community_posts", "status IN ('published','hidden','withdrawn')")
    op.create_index("ix_community_posts_status_feed", "community_posts", ["status", "published_at", "id"])

    op.create_table("community_release", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
                    sa.Column("read_only", sa.Boolean(), nullable=False, server_default="false"),
                    sa.CheckConstraint("id = 1", name="ck_community_release_singleton"))
    op.execute("INSERT INTO community_release (id) VALUES (1)")
    op.create_table("community_profiles",
                    uuid_col("owner_id", "auth_accounts.id", primary_key=True, ondelete="CASCADE"),
                    varchar("nickname", 30, default=""),
                    sa.Column("avatar", sa.Integer(), nullable=False, server_default="0"),
                    timestamp("restricted_until"), varchar("restriction_reason", 500, nullable=True),
                    uuid_col("restriction_action_id", nullable=True),
                    sa.CheckConstraint("avatar BETWEEN 0 AND 2", name="ck_community_avatar"))
    op.create_table("community_post_revisions",
                    uuid_col("post_id", "community_posts.id", primary_key=True, ondelete="CASCADE"),
                    sa.Column("revision", sa.Integer(), primary_key=True),
                    sa.Column("snapshot", sa.JSON(), nullable=False), timestamp("created_at", required=True))
    op.execute("""INSERT INTO community_post_revisions (post_id, revision, snapshot)
                  SELECT id, 1, json_build_object('title', title, 'body', body, 'author', author, 'city', city,
                              'kind', kind, 'stops', stops, 'cover', cover, 'media_ids', media_ids)
                  FROM community_posts""")
    op.create_table("community_publishes",
                    uuid_col("owner_id", "auth_accounts.id", primary_key=True, ondelete="CASCADE"),
                    identity("request_id"), varchar("fingerprint", 64), uuid_col("post_id"))
    op.create_table("community_cases", identity(),
                    uuid_col("post_id", "community_posts.id", ondelete="RESTRICT"),
                    varchar("status", 12), sa.Column("version", sa.Integer(), nullable=False),
                    varchar("resolution", 12, nullable=True),
                    timestamp("created_at", required=True), timestamp("resolved_at"))
    op.create_index("uq_community_cases_open", "community_cases", ["post_id"], unique=True,
                    postgresql_where=sa.text("status = 'open'"))
    op.create_index("ix_community_cases_queue", "community_cases", ["status", "created_at"])
    op.create_table("community_reports", identity(),
                    uuid_col("case_id", "community_cases.id", ondelete="CASCADE"),
                    uuid_col("post_id", "community_posts.id", ondelete="RESTRICT"),
                    uuid_col("reporter_id", "auth_accounts.id", nullable=True, ondelete="SET NULL"),
                    sa.Column("revision", sa.Integer(), nullable=False), varchar("category", 16),
                    varchar("description", 800), timestamp("created_at", required=True),
                    sa.UniqueConstraint("reporter_id", "post_id", "revision", name="uq_community_report_revision"))
    op.create_table("community_audit", identity(), uuid_col("actor_id"),
                    uuid_col("target_id", nullable=True), uuid_col("subject_id", nullable=True),
                    varchar("action", 32), varchar("reason", 500), varchar("before", 100),
                    varchar("after", 100), timestamp("created_at", required=True))
    op.create_table("community_notices", identity(),
                    uuid_col("owner_id", "auth_accounts.id", ondelete="CASCADE"),
                    uuid_col("action_id", nullable=True), varchar("title", 100), varchar("message", 600),
                    timestamp("read_at"), timestamp("created_at", required=True))
    op.create_table("community_appeals", identity(),
                    uuid_col("action_id", "community_audit.id", ondelete="CASCADE"),
                    uuid_col("owner_id", "auth_accounts.id", nullable=True, ondelete="SET NULL"),
                    varchar("reason", 800), varchar("status", 16), sa.Column("version", sa.Integer(), nullable=False),
                    varchar("resolution", 500, nullable=True), timestamp("created_at", required=True),
                    timestamp("resolved_at"), sa.UniqueConstraint("action_id"))
    for table, columns in (
        ("community_cases", ("post_id",)),
        ("community_reports", ("post_id", "case_id", "reporter_id")),
        ("community_audit", ("subject_id", "created_at")),
        ("community_notices", ("owner_id",)),
        ("community_appeals", ("owner_id",)),
    ):
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    # An older reader would expose every hidden post as public.
    raise RuntimeError("Community visibility is irreversible; disable the community or use a visibility-aware rollback.")
