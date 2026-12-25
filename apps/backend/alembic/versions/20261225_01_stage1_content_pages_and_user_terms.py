"""阶段 1：新增独立单页表 content_pages，并为 users 增加注册协议版本留痕字段。

Revision ID: 20261225_01
Revises: 20261208_01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261225_01"
down_revision = "20261208_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_pages",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column(
            "slug", sa.String(length=64), nullable=False, comment="全站唯一单页路径别名，如 term，创建后锁定不可改"
        ),
        sa.Column(
            "category_code",
            sa.String(length=32),
            nullable=False,
            comment="单页分类编码：legal/membership/help/general",
        ),
        sa.Column("title", sa.String(length=150), nullable=False, comment="单页标题"),
        sa.Column("content_format", sa.String(length=32), nullable=False, comment="单页受限 HTML 格式版本"),
        sa.Column("content_html", sa.Text(), nullable=False, comment="经服务端受限 HTML 净化后的单页正文"),
        sa.Column("version", sa.Integer(), nullable=False, comment="单页内容版本号，协议正文变更时自动递增"),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=True,
            comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, comment="启用状态"),
        sa.Column("remark", sa.String(length=300), nullable=False, comment="运营内部备注，不对外暴露"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="编辑乐观锁版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.CheckConstraint("slug ~ '^[a-z][a-z0-9_-]{1,63}$'", name="ck_content_pages_slug"),
        sa.CheckConstraint(
            "category_code IN ('legal', 'membership', 'help', 'general')",
            name="ck_content_pages_category",
        ),
        sa.CheckConstraint("length(btrim(title)) > 0", name="ck_content_pages_title"),
        sa.CheckConstraint("content_format IN ('page_html_v1')", name="ck_content_pages_format"),
        sa.CheckConstraint("version > 0", name="ck_content_pages_version"),
        sa.CheckConstraint("sort_order IS NULL OR sort_order >= 0", name="ck_content_pages_sort_order"),
        sa.CheckConstraint("revision > 0", name="ck_content_pages_revision"),
        sa.PrimaryKeyConstraint("id", name="pk_content_pages"),
        sa.UniqueConstraint("slug", name="uq_content_pages_slug"),
        comment="独立单页与条款协议内容（如注册协议 term、会员权益页等）",
    )
    op.create_index(
        "ix_content_pages_category_sort",
        "content_pages",
        ["category_code", "is_active", "sort_order", "id"],
        unique=False,
    )

    op.add_column(
        "users",
        sa.Column("agreed_terms_version", sa.Integer(), nullable=True, comment="注册时同意的条款协议版本号"),
    )
    op.add_column(
        "users",
        sa.Column(
            "agreed_terms_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="注册同意条款协议时间（UTC）",
        ),
    )
    op.create_check_constraint(
        "ck_users_agreed_terms",
        "users",
        "(agreed_terms_version IS NULL AND agreed_terms_at IS NULL) OR "
        "(agreed_terms_version IS NOT NULL AND agreed_terms_version > 0 AND agreed_terms_at IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_agreed_terms", "users", type_="check")
    op.drop_column("users", "agreed_terms_at")
    op.drop_column("users", "agreed_terms_version")
    op.drop_index("ix_content_pages_category_sort", table_name="content_pages")
    op.drop_table("content_pages")
