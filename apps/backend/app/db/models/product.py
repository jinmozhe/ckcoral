import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_categories"
    __table_args__ = (
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_product_category_parent"),
        CheckConstraint("revision > 0", name="ck_product_category_revision"),
        CheckConstraint("sort_order >= 0", name="ck_product_category_sort"),
        CheckConstraint("points_earn_ratio >= 0 AND points_earn_ratio <= 10", name="ck_product_category_points_ratio"),
        CheckConstraint("purchase_mode IN ('single_direct', 'normal_goods')", name="ck_product_category_purchase_mode"),
        Index("ix_product_category_parent_sort", "parent_id", "sort_order", "id"),
        Index("ix_product_categories_icon", "icon_asset_id", postgresql_where=text("icon_asset_id IS NOT NULL")),
        Index("uq_product_categories_slug", "slug", unique=True, postgresql_where=text("slug IS NOT NULL")),
        {"comment": "商品三级分类"},
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="分类名称")
    slug: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None, comment="可选分类路径别名")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=True, index=True, comment="父分类 ID"
    )
    icon_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), nullable=True, comment="分类图标资产 ID"
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="分类简述，HTML 字符串")
    points_earn_ratio: Mapped[Decimal] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=Decimal("0.0000"),
        comment="成交现金换积分比率，如 0.1000 表示每元赠 0.1 分",
    )
    purchase_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="single_direct",
        comment="分类商品销售类型：single_direct 单件直购 / normal_goods 正常物品",
    )
    sort_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="分类启用状态")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑版本")


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("product_type IN ('physical', 'virtual')", name="ck_products_type"),
        CheckConstraint("sale_mode IN ('direct_meetup', 'standard_commerce')", name="ck_products_sale_mode"),
        CheckConstraint("status IN ('draft', 'on_sale', 'off_sale')", name="ck_products_status"),
        CheckConstraint("revision > 0", name="ck_products_revision"),
        CheckConstraint("description_version IN (0, 1)", name="ck_products_description_version"),
        CheckConstraint("purchase_limit_quantity >= 0", name="ck_products_purchase_limit"),
        CheckConstraint("home_recommend_sort >= 0", name="ck_products_home_recommend_sort"),
        Index("ix_products_category_status", "category_id", "status", "id"),
        Index("ix_products_sn", "sn"),
        Index("ix_products_sale_batch", "sale_mode", "is_batch_sealed", "is_sold_out", "status"),
        Index(
            "ix_products_home_recommend",
            text("home_recommend_sort ASC NULLS LAST"),
            text("id DESC"),
            postgresql_where=text("is_home_recommended IS TRUE"),
        ),
        {"comment": "商品 SPU 资料，不保存库存"},
    )
    sn: Mapped[str | None] = mapped_column(
        String(64), nullable=True, default=None, comment="业务货号，用于直购展示与搜索"
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, comment="商品名称")
    description: Mapped[str] = mapped_column(
        Text, nullable=False, default="", comment="商品受限 HTML，旧数据须显式迁移"
    )
    description_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, comment="0 未审计 legacy；1 受限 HTML v1"
    )
    product_type: Mapped[str] = mapped_column(String(16), nullable=False, comment="实物或虚拟商品")
    sale_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="direct_meetup",
        comment="销售模式：direct_meetup 单件直购 / standard_commerce 标准电商",
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=False, index=True, comment="商品分类 ID"
    )
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("brands.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="可选品牌",
    )
    video_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), nullable=True, default=None, comment="可选商品展示视频资产 ID"
    )
    purchase_limit_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="每用户跨 SKU 累计限购，零为不限"
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft", comment="草稿、上架或下架")
    is_batch_sealed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="批次封存锁：封存后不随整批开售或取消自动重新上架"
    )
    batch_code: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None, comment="所属备货批次编号")
    is_sold_out: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="单件直购已成交终态标记，成交后永不重新上架"
    )
    is_home_recommended: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="是否由管理员指定为首页推荐"
    )
    home_recommend_sort: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="首页推荐排序权重，值越小越靠前，NULL 表示未人工设置自动排最后"
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="商品及变体的编辑版本")


class ProductSku(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_skus"
    __table_args__ = (
        CheckConstraint("price >= 0 AND price < 'Infinity'::numeric", name="ck_product_skus_price"),
        CheckConstraint("cost_price >= 0 AND cost_price < 'Infinity'::numeric", name="ck_product_skus_cost"),
        CheckConstraint("market_price >= 0 AND market_price < 'Infinity'::numeric", name="ck_product_skus_market"),
        CheckConstraint("sku_no >= 0", name="ck_product_skus_number"),
        CheckConstraint("jsonb_typeof(wholesale_prices) = 'array'", name="ck_product_skus_wholesale"),
        CheckConstraint("weight_grams >= 0", name="ck_product_skus_weight"),
        CheckConstraint("jsonb_typeof(specifications) = 'object'", name="ck_product_skus_specifications"),
        UniqueConstraint("id", "product_id", name="uq_product_sku_owner"),
        Index(
            "uq_product_sku_current_number",
            "product_id",
            "sku_no",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
        Index(
            "uq_product_sku_current_key",
            "product_id",
            "specification_key",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
        {"comment": "稳定商品变体，不删除重建"},
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True, comment="所属商品 ID"
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, comment="全局唯一 SKU 编码")
    image_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), nullable=True, index=True, comment="可选 SKU 专属商品图片"
    )
    sku_no: Mapped[int] = mapped_column(Integer, nullable=False, comment="商品内序号，无规格固定为零")
    specification_key: Mapped[str] = mapped_column(
        String(1000), nullable=False, comment="由采用关系生成的稳定规格组合键"
    )
    specifications: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, comment="规格组合，无规格为空对象")
    price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, comment="基础售价人民币元")
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), comment="仅管理端可见的成本价")
    market_price: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), comment="展示市场参考价")
    wholesale_prices: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, comment="批发阶梯，金额用十进制字符串"
    )
    weight_grams: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="选填物流克重，不参与运费")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="变体是否启用")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="规格转换归档时间，不重新启用"
    )


class ProductDetailImage(Base):
    __tablename__ = "product_detail_images"
    __table_args__ = (
        UniqueConstraint("product_id", "position", name="uq_product_detail_image_position"),
        CheckConstraint("position >= 0", name="ck_product_detail_image_position"),
        Index("ix_product_detail_images_asset", "asset_id"),
        {"comment": "商品详情切片图片的独立有序资产引用"},
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True, comment="所属商品"
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), primary_key=True, comment="引用图片资产"
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, comment="详情集合内连续展示序号")


class ProductImage(Base):
    __tablename__ = "product_images"
    __table_args__ = (
        UniqueConstraint("product_id", "position", name="uq_product_image_position"),
        CheckConstraint("position >= 0", name="ck_product_image_position"),
        Index("ix_product_images_asset", "asset_id"),
        {"comment": "商品图片资产引用，首张为主图"},
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True, comment="所属商品"
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"), primary_key=True, comment="引用图片资产"
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, comment="图片排序")


class ProductExtraCategory(Base):
    __tablename__ = "product_extra_categories"
    __table_args__ = (
        Index("ix_product_extra_categories_category", "category_id"),
        {"comment": "商品扩展分类多对多关联，主分类仍位于 products.category_id"},
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True, comment="商品 ID"
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_categories.id", ondelete="RESTRICT"), primary_key=True, comment="扩展分类 ID"
    )
