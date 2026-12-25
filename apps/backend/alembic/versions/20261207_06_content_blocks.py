"""创建内容碎片表 content_blocks 与资产引用表 content_block_assets（默认空表）。

Revision ID: 20261207_06
Revises: 20261207_05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261207_06"
down_revision: str | None = "20261207_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_blocks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "code",
            sa.String(length=64),
            nullable=False,
            comment="全站唯一调用编码，如 home_notice，创建后锁定不可改",
        ),
        sa.Column("name", sa.String(length=120), nullable=False, comment="内容碎片名称"),
        sa.Column(
            "description",
            sa.String(length=300),
            nullable=False,
            comment="碎片用途与投放位置说明，仅后台可见",
        ),
        sa.Column("content_format", sa.String(length=32), nullable=False, comment="内容格式版本标识"),
        sa.Column(
            "content_html",
            sa.Text(),
            nullable=False,
            comment="经服务端 block_html_v1 净化规范化后的 HTML 正文",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, comment="启用状态"),
        sa.Column(
            "starts_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="可选定时生效时间（UTC），空表示立即生效",
        ),
        sa.Column(
            "ends_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="可选定时失效时间（UTC），空表示长期有效",
        ),
        sa.Column("remark", sa.String(length=300), nullable=False, comment="运营内部备注，不对外暴露"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="编辑版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_content_blocks_code"),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9_-]{1,63}$'", name="ck_content_blocks_code"),
        sa.CheckConstraint("length(btrim(name)) > 0", name="ck_content_blocks_name"),
        sa.CheckConstraint("content_format IN ('block_html_v1')", name="ck_content_blocks_format"),
        sa.CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_content_blocks_schedule_range",
        ),
        sa.CheckConstraint("revision > 0", name="ck_content_blocks_revision"),
        comment="全站唯一编码内容碎片，支持纯文字、纯图片、图文混排及超链接，默认空表",
    )
    op.create_index(
        "ix_content_blocks_active_schedule",
        "content_blocks",
        ["is_active", "starts_at", "ends_at"],
        unique=False,
    )

    op.create_table(
        "content_block_assets",
        sa.Column("block_id", sa.Uuid(), nullable=False, comment="所属内容碎片 ID"),
        sa.Column("asset_id", sa.Uuid(), nullable=False, comment="引用的图片资产 ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="引用建立时间（UTC）"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["block_id"], ["content_blocks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("block_id", "asset_id"),
        comment="内容碎片与图片资产引用关系，用于阻止误删正在使用的图片资产",
    )
    op.create_index("ix_content_block_assets_asset_id", "content_block_assets", ["asset_id"], unique=False)


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM content_blocks) "
        "THEN RAISE EXCEPTION 'Remove content blocks through administration before downgrade'; END IF; END $$"
    )
    op.drop_index("ix_content_block_assets_asset_id", table_name="content_block_assets")
    op.drop_table("content_block_assets")

    op.drop_index("ix_content_blocks_active_schedule", table_name="content_blocks")
    op.drop_table("content_blocks")
