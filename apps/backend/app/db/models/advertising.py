"""广告分类与广告内容数据模型。"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AdCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ad_categories"
    __table_args__ = (
        UniqueConstraint("code", name="uq_ad_categories_code"),
        CheckConstraint("code ~ '^[a-z][a-z0-9_-]{1,63}$'", name="ck_ad_categories_code"),
        CheckConstraint("length(btrim(name)) > 0", name="ck_ad_categories_name"),
        CheckConstraint("layout_type IN ('carousel', 'single', 'grid')", name="ck_ad_categories_layout_type"),
        CheckConstraint("max_items >= 1 AND max_items <= 20", name="ck_ad_categories_max_items"),
        CheckConstraint("recommended_width IS NULL OR recommended_width > 0", name="ck_ad_categories_rec_width"),
        CheckConstraint("recommended_height IS NULL OR recommended_height > 0", name="ck_ad_categories_rec_height"),
        CheckConstraint("sort_order >= 0", name="ck_ad_categories_sort"),
        CheckConstraint("revision > 0", name="ck_ad_categories_revision"),
        Index("ix_ad_categories_active_sort", "is_active", "sort_order", "id"),
        {"comment": "广告分类，按稳定编码供前端页面调用，默认空表"},
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False, comment="前端调用唯一编码，如 home、mine")
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="广告分类名称")
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="投放位置说明与使用提示")
    layout_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="carousel", comment="展示形态：carousel 轮播 / single 单图 / grid 宫格"
    )
    max_items: Mapped[int] = mapped_column(Integer, nullable=False, default=5, comment="单次前台最多展示条数")
    recommended_width: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="建议图片宽度，单位像素"
    )
    recommended_height: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="建议图片高度，单位像素"
    )
    sort_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="广告分类总开关")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑版本")


class Ad(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ads"
    __table_args__ = (
        CheckConstraint("length(btrim(title)) > 0", name="ck_ads_title"),
        CheckConstraint("bg_color IS NULL OR bg_color ~ '^#[0-9A-Fa-f]{6}$'", name="ck_ads_bg_color"),
        CheckConstraint("link_type IN ('none', 'product', 'category', 'miniapp_page')", name="ck_ads_link_type"),
        CheckConstraint(
            "(link_type = 'none' AND target_product_id IS NULL AND target_category_id IS NULL AND link_value IS NULL)"
            " OR (link_type = 'product' AND target_product_id IS NOT NULL AND target_category_id IS NULL"
            " AND link_value IS NULL)"
            " OR (link_type = 'category' AND target_category_id IS NOT NULL AND target_product_id IS NULL"
            " AND link_value IS NULL)"
            " OR (link_type = 'miniapp_page' AND link_value IS NOT NULL AND length(btrim(link_value)) > 0"
            " AND target_product_id IS NULL AND target_category_id IS NULL)",
            name="ck_ads_link_target",
        ),
        CheckConstraint("audience_type IN ('all', 'guest_only', 'member_only')", name="ck_ads_audience_type"),
        CheckConstraint("ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at", name="ck_ads_schedule_range"),
        CheckConstraint("sort_order >= 0", name="ck_ads_sort"),
        CheckConstraint("revision > 0", name="ck_ads_revision"),
        Index("ix_ads_category_active_sort", "category_id", "is_active", "sort_order", "id"),
        Index("ix_ads_image_asset", "image_asset_id"),
        Index("ix_ads_target_product", "target_product_id", postgresql_where=text("target_product_id IS NOT NULL")),
        Index("ix_ads_target_category", "target_category_id", postgresql_where=text("target_category_id IS NOT NULL")),
        Index("ix_ads_schedule", "is_active", "starts_at", "ends_at"),
        {"comment": "广告内容，归属于广告分类并支持排期投放与结构化跳转"},
    )

    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("ad_categories.id", ondelete="RESTRICT"), nullable=False, comment="所属广告分类 ID"
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False, comment="广告标题")
    subtitle: Mapped[str | None] = mapped_column(String(120), nullable=True, default=None, comment="可选副标题或角标")
    image_asset_id: Mapped[UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False, comment="广告图片资产 ID"
    )
    bg_color: Mapped[str | None] = mapped_column(
        String(16), nullable=True, default=None, comment="可选占位背景色（#RRGGBB）"
    )
    link_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="none",
        comment="跳转类型：none 无跳转 / product 商品 / category 分类 / miniapp_page 小程序路径",
    )
    target_product_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=True, default=None, comment="绑定的目标商品 ID"
    )
    target_category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_categories.id", ondelete="RESTRICT"),
        nullable=True,
        default=None,
        comment="绑定的目标商品分类 ID",
    )
    link_value: Mapped[str | None] = mapped_column(
        String(500), nullable=True, default=None, comment="小程序内部页面路径"
    )
    audience_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="all",
        comment="定向人群：all 全员 / guest_only 仅游客 / member_only 仅已绑手机号会员",
    )
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="定时生效时间（UTC），空表示立即生效"
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="定时失效时间（UTC），空表示长期有效"
    )
    sort_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="广告启用状态")
    remark: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="运营内部备注，不对外暴露")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑版本")
