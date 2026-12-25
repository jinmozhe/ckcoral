"""创建广告分类表 ad_categories 与广告内容表 ads（默认空表）。

Revision ID: 20261207_05
Revises: 20261207_04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261207_05"
down_revision: str | None = "20261207_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ad_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False, comment="前端调用唯一编码，如 home、mine"),
        sa.Column("name", sa.String(length=100), nullable=False, comment="广告分类名称"),
        sa.Column("description", sa.String(length=300), nullable=False, comment="投放位置说明与使用提示"),
        sa.Column(
            "layout_type",
            sa.String(length=24),
            nullable=False,
            comment="展示形态：carousel 轮播 / single 单图 / grid 宫格",
        ),
        sa.Column("max_items", sa.Integer(), nullable=False, comment="单次前台最多展示条数"),
        sa.Column("recommended_width", sa.Integer(), nullable=True, comment="建议图片宽度，单位像素"),
        sa.Column("recommended_height", sa.Integer(), nullable=True, comment="建议图片高度，单位像素"),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=True,
            comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, comment="广告分类总开关"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="编辑版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_ad_categories_code"),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9_-]{1,63}$'", name="ck_ad_categories_code"),
        sa.CheckConstraint("length(btrim(name)) > 0", name="ck_ad_categories_name"),
        sa.CheckConstraint("layout_type IN ('carousel', 'single', 'grid')", name="ck_ad_categories_layout_type"),
        sa.CheckConstraint("max_items >= 1 AND max_items <= 20", name="ck_ad_categories_max_items"),
        sa.CheckConstraint("recommended_width IS NULL OR recommended_width > 0", name="ck_ad_categories_rec_width"),
        sa.CheckConstraint("recommended_height IS NULL OR recommended_height > 0", name="ck_ad_categories_rec_height"),
        sa.CheckConstraint("sort_order >= 0", name="ck_ad_categories_sort"),
        sa.CheckConstraint("revision > 0", name="ck_ad_categories_revision"),
        comment="广告分类，按稳定编码供前端页面调用，默认空表",
    )
    op.create_index("ix_ad_categories_active_sort", "ad_categories", ["is_active", "sort_order", "id"], unique=False)

    op.create_table(
        "ads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False, comment="所属广告分类 ID"),
        sa.Column("title", sa.String(length=120), nullable=False, comment="广告标题"),
        sa.Column("subtitle", sa.String(length=120), nullable=True, comment="可选副标题或角标"),
        sa.Column("image_asset_id", sa.Uuid(), nullable=False, comment="广告图片资产 ID"),
        sa.Column("bg_color", sa.String(length=16), nullable=True, comment="可选占位背景色（#RRGGBB）"),
        sa.Column(
            "link_type",
            sa.String(length=24),
            nullable=False,
            comment="跳转类型：none 无跳转 / product 商品 / category 分类 / miniapp_page 小程序路径",
        ),
        sa.Column("target_product_id", sa.Uuid(), nullable=True, comment="绑定的目标商品 ID"),
        sa.Column("target_category_id", sa.Uuid(), nullable=True, comment="绑定的目标商品分类 ID"),
        sa.Column("link_value", sa.String(length=500), nullable=True, comment="小程序内部页面路径"),
        sa.Column(
            "audience_type",
            sa.String(length=24),
            nullable=False,
            comment="定向人群：all 全员 / guest_only 仅游客 / member_only 仅已绑手机号会员",
        ),
        sa.Column(
            "starts_at", sa.DateTime(timezone=True), nullable=True, comment="定时生效时间（UTC），空表示立即生效"
        ),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True, comment="定时失效时间（UTC），空表示长期有效"),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=True,
            comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, comment="广告启用状态"),
        sa.Column("remark", sa.String(length=300), nullable=False, comment="运营内部备注，不对外暴露"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="编辑版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["category_id"], ["ad_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["image_asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_category_id"], ["product_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("length(btrim(title)) > 0", name="ck_ads_title"),
        sa.CheckConstraint("bg_color IS NULL OR bg_color ~ '^#[0-9A-Fa-f]{6}$'", name="ck_ads_bg_color"),
        sa.CheckConstraint("link_type IN ('none', 'product', 'category', 'miniapp_page')", name="ck_ads_link_type"),
        sa.CheckConstraint(
            "(link_type = 'none' AND target_product_id IS NULL AND target_category_id IS NULL AND link_value IS NULL)"
            " OR (link_type = 'product' AND target_product_id IS NOT NULL AND target_category_id IS NULL"
            " AND link_value IS NULL)"
            " OR (link_type = 'category' AND target_category_id IS NOT NULL AND target_product_id IS NULL"
            " AND link_value IS NULL)"
            " OR (link_type = 'miniapp_page' AND link_value IS NOT NULL AND length(btrim(link_value)) > 0"
            " AND target_product_id IS NULL AND target_category_id IS NULL)",
            name="ck_ads_link_target",
        ),
        sa.CheckConstraint("audience_type IN ('all', 'guest_only', 'member_only')", name="ck_ads_audience_type"),
        sa.CheckConstraint("ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at", name="ck_ads_schedule_range"),
        sa.CheckConstraint("sort_order >= 0", name="ck_ads_sort"),
        sa.CheckConstraint("revision > 0", name="ck_ads_revision"),
        comment="广告内容，归属于广告分类并支持排期投放与结构化跳转",
    )
    op.create_index(
        "ix_ads_category_active_sort", "ads", ["category_id", "is_active", "sort_order", "id"], unique=False
    )
    op.create_index("ix_ads_image_asset", "ads", ["image_asset_id"], unique=False)
    op.create_index(
        "ix_ads_target_product",
        "ads",
        ["target_product_id"],
        unique=False,
        postgresql_where=sa.text("target_product_id IS NOT NULL"),
    )
    op.create_index(
        "ix_ads_target_category",
        "ads",
        ["target_category_id"],
        unique=False,
        postgresql_where=sa.text("target_category_id IS NOT NULL"),
    )
    op.create_index("ix_ads_schedule", "ads", ["is_active", "starts_at", "ends_at"], unique=False)


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM ads) OR EXISTS (SELECT 1 FROM ad_categories) "
        "THEN RAISE EXCEPTION 'Remove advertising data through administration before downgrade'; END IF; END $$"
    )
    op.drop_index("ix_ads_schedule", table_name="ads")
    op.drop_index(
        "ix_ads_target_category", table_name="ads", postgresql_where=sa.text("target_category_id IS NOT NULL")
    )
    op.drop_index("ix_ads_target_product", table_name="ads", postgresql_where=sa.text("target_product_id IS NOT NULL"))
    op.drop_index("ix_ads_image_asset", table_name="ads")
    op.drop_index("ix_ads_category_active_sort", table_name="ads")
    op.drop_table("ads")

    op.drop_index("ix_ad_categories_active_sort", table_name="ad_categories")
    op.drop_table("ad_categories")
