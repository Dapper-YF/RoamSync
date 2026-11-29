"""Add the Discover community and its demonstration posts."""
from uuid import UUID

from alembic import op
import sqlalchemy as sa

revision = "20261126_0047"
down_revision = "20261119_0046"
branch_labels = None
depends_on = None

SAMPLES = [
    ("journal", "在宽窄巷子慢走一下午", "绕进旁边的小巷，给喝茶和散步留一段时间。", "阿橙", "成都", "chengdu-kuanzhai-0-480.jpg"),
    ("place", "在玄武湖给自己留一小时", "沿湖留意树影和城墙，也可以在长椅上坐一会儿。", "书旅人", "南京", "nanjing-xuanwu-0-480.jpg"),
    ("journal", "只带相机逛西湖", "看到有意思的光就停下来。想把湖边当成散步的一天。", "晚风", "杭州", "hangzhou-west-lake-0-480.jpg"),
    ("route", "厦门半日，从展厅走到海边", "先把下午留给展厅，再去海边散步。两站之间留了换乘时间。", "小禾", "厦门", "xiamen-baicheng-beach-0-480.jpg"),
    ("place", "在厦门看一小时展览", "馆内可以按自己感兴趣的展厅慢慢看，出发前查一下开放安排。", "栗子", "厦门", "xiamen-city-museum-0-480.jpg"),
    ("journal", "公园里的一杯茶", "给午后留点空，坐一坐，再沿公园小路走一圈。", "阿橙", "成都", "chengdu-renmin-0-480.jpg"),
    ("place", "雨天去看丝绸", "下雨时留出一段室内时间，看看织物的纹样变化。", "林间风", "杭州", "hangzhou-silk-museum-0-480.jpg"),
    ("journal", "把周末留给海边", "去海边听听浪，傍晚再回城里吃饭。", "江城散步", "连云港", "lianyungang-liandao-0-480.jpg"),
]

ROUTE = [
    dict(name="厦门市博物馆", category="culture", longitude=118.109209, latitude=24.490970,
         offset_minutes=0, duration_minutes=75, provider_id="B025004043", cost_fen=None),
    dict(name="白城沙滩", category="nature", longitude=118.100875, latitude=24.432281,
         offset_minutes=120, duration_minutes=50, provider_id="B0FFF0DUAW", cost_fen=None),
]


def upgrade():
    posts = op.create_table(
        "community_posts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="CASCADE")),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("author", sa.String(30), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("cover", sa.String(120)),
        sa.Column("stops", sa.JSON(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_community_posts_owner_id", "community_posts", ["owner_id"])
    op.create_index("ix_community_posts_feed", "community_posts", ["published_at", "id"])
    op.create_table(
        "community_bookmarks",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("post_id", sa.Uuid(), sa.ForeignKey("community_posts.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_community_bookmarks_post_id", "community_bookmarks", ["post_id"])
    op.create_table(
        "community_imports",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("auth_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
    )
    op.bulk_insert(posts, [
        dict(id=UUID(f"e1047000-0000-4000-8000-{index:012d}"), kind=kind, title=title,
             body=body, author=author, city=city, cover=cover, stops=ROUTE if kind == "route" else [])
        for index, (kind, title, body, author, city, cover) in enumerate(SAMPLES, 1)
    ])


def downgrade():
    op.drop_table("community_imports")
    op.drop_table("community_bookmarks")
    op.drop_table("community_posts")
