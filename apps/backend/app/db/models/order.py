from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="uq_order_user_request"),
        UniqueConstraint("accepted_payment_attempt_id", name="uq_orders_accepted_payment_attempt"),
        UniqueConstraint("zero_confirmation_id", name="uq_orders_zero_confirmation"),
        ForeignKeyConstraint(
            ["accepted_payment_attempt_id", "id"],
            ["payment_attempts.id", "payment_attempts.order_id"],
            ondelete="RESTRICT",
            name="fk_orders_accepted_payment_same_order",
            use_alter=True,
        ),
        CheckConstraint(
            "status IN ('pending_payment', 'pending_meetup', 'paid', 'completed', 'cancelled')",
            name="ck_order_status",
        ),
        CheckConstraint("order_mode IN ('standard_commerce', 'direct_meetup')", name="ck_order_mode"),
        CheckConstraint("product_type IN ('physical', 'virtual')", name="ck_order_product_type"),
        CheckConstraint(
            "items_amount >= 0 AND freight_amount >= 0 AND points_discount_amount >= 0 AND rank_discount_amount >= 0 "
            "AND points_used >= 0 AND total_amount >= 0 AND ("
            "(order_mode = 'standard_commerce' AND total_amount = items_amount + freight_amount) OR "
            "(order_mode = 'direct_meetup' AND total_amount = items_amount - points_discount_amount + freight_amount)"
            ")",
            name="ck_order_amounts",
        ),
        CheckConstraint("currency IN ('HKD', 'CNY')", name="ck_order_currency"),
        CheckConstraint("revision > 0", name="ck_order_revision"),
        CheckConstraint("jsonb_typeof(shipping_snapshot) = 'object'", name="ck_order_shipping_snapshot"),
        CheckConstraint("jsonb_typeof(buyer_level_snapshot) = 'object'", name="ck_order_buyer_level_snapshot"),
        CheckConstraint(
            "commission_result_snapshot IS NULL OR jsonb_typeof(commission_result_snapshot) = 'object'",
            name="ck_order_commission_result_snapshot",
        ),
        CheckConstraint(
            "(order_mode = 'direct_meetup' AND (address_snapshot IS NULL OR jsonb_typeof(address_snapshot) = 'object')) OR "
            "(order_mode = 'standard_commerce' AND product_type = 'physical' AND address_snapshot IS NOT NULL AND jsonb_typeof(address_snapshot) = 'object') OR "
            "(order_mode = 'standard_commerce' AND product_type = 'virtual' AND address_snapshot IS NULL)",
            name="ck_order_address_snapshot",
        ),
        CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) OR (status <> 'completed' AND completed_at IS NULL)",
            name="ck_order_completed_fact",
        ),
        CheckConstraint(
            "(status = 'paid' AND paid_at IS NOT NULL AND settlement_kind IS NOT NULL) OR (status <> 'paid' AND paid_at IS NULL AND settlement_kind IS NULL)",
            name="ck_order_paid_fact",
        ),
        CheckConstraint(
            "(settlement_kind = 'channel' AND accepted_payment_attempt_id IS NOT NULL AND zero_confirmation_id IS NULL) OR "
            "(settlement_kind = 'zero_amount' AND accepted_payment_attempt_id IS NULL AND zero_confirmation_id IS NOT NULL) OR "
            "(settlement_kind IS NULL AND accepted_payment_attempt_id IS NULL AND zero_confirmation_id IS NULL)",
            name="ck_order_settlement_fact",
        ),
        CheckConstraint(
            "(acceptance_status = 'pending' AND accepted_at IS NULL AND accepted_by_id IS NULL) OR "
            "(acceptance_status = 'accepted' AND accepted_at IS NOT NULL AND accepted_by_id IS NOT NULL)",
            name="ck_order_acceptance_fact",
        ),
        CheckConstraint(
            "(status = 'cancelled' AND cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL) OR (status <> 'cancelled' AND cancelled_at IS NULL AND cancel_reason IS NULL)",
            name="ck_order_cancel_fact",
        ),
        Index("ix_orders_user_created", "user_id", "created_at", "id"),
        Index("ix_orders_mode_status", "order_mode", "status", "id"),
        Index("ix_orders_expiry", "expires_at", "id", postgresql_where="status = 'pending_payment'"),
        {"comment": "交易订单与不可变计价快照"},
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), comment="下单用户")
    request_id: Mapped[UUID] = mapped_column(comment="用户范围幂等请求号")
    request_hash: Mapped[str] = mapped_column(String(64), comment="规范化请求摘要")
    quote_fingerprint: Mapped[str] = mapped_column(String(64), comment="成交报价指纹")
    order_no: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True, comment="业务可读订单号")
    order_mode: Mapped[str] = mapped_column(
        String(24),
        default="standard_commerce",
        comment="订单模式：standard_commerce 标准电商 / direct_meetup 单件直购当面交收",
    )
    product_type: Mapped[str] = mapped_column(String(16), comment="实物或虚拟，禁止混单")
    status: Mapped[str] = mapped_column(String(24), default="pending_payment", comment="订单状态")
    currency: Mapped[str] = mapped_column(String(3), default="CNY", comment="币种：HKD 或 CNY")
    original_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), nullable=True, default=None, comment="商品原价总额（折前）"
    )
    rank_discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), comment="会员等级优惠金额"
    )
    points_used: Mapped[int] = mapped_column(Integer, default=0, comment="下单自动抵扣积分数")
    points_discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), comment="积分抵扣金额"
    )
    items_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), comment="商品折后金额")
    freight_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), comment="运费")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), comment="待交易或应付金额")
    address_snapshot: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True, comment="收货地址快照"
    )
    shipping_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, comment="平台运费与规则快照")
    buyer_level_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("member_levels.id", ondelete="RESTRICT"), nullable=True, comment="成交会员等级"
    )
    buyer_level_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, comment="会员身份与折扣快照")
    commission_policy_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commission_policies.id", ondelete="RESTRICT"), nullable=True, comment="成交分佣政策"
    )
    commission_result_snapshot: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True, comment="可信成交后的三级分佣决策快照"
    )
    pricing_version: Mapped[str] = mapped_column(String(32), comment="计价规则版本")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), comment="待付款截止时间")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, comment="可信支付确认时间")
    accepted_payment_attempt_id: Mapped[UUID | None] = mapped_column(nullable=True, comment="已接受的正额支付意图")
    settlement_kind: Mapped[str | None] = mapped_column(String(16), nullable=True, comment="渠道或零元内部成交")
    zero_confirmation_id: Mapped[UUID | None] = mapped_column(nullable=True, comment="零元订单内部确认号")
    acceptance_status: Mapped[str] = mapped_column(String(16), default="pending", comment="平台接单状态")
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("admins.id", ondelete="RESTRICT"), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, comment="取消时间")
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="取消原因")
    cancelled_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("admins.id", ondelete="RESTRICT"), nullable=True, default=None, comment="客服取消经办管理员"
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="线下当面交收完成时间（UTC）"
    )
    completed_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("admins.id", ondelete="RESTRICT"), nullable=True, default=None, comment="当面成交确认经办管理员"
    )
    admin_remark: Mapped[str] = mapped_column(String(500), default="", comment="运营内部备注，修改不影响金额状态")
    revision: Mapped[int] = mapped_column(Integer, default=1, comment="状态版本")


class OrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "sku_id", name="uq_order_item_sku"),
        UniqueConstraint("id", "order_id", name="uq_order_item_id_order"),
        UniqueConstraint("id", "product_id", name="uq_order_item_id_product"),
        ForeignKeyConstraint(
            ["sku_id", "product_id"],
            ["product_skus.id", "product_skus.product_id"],
            ondelete="RESTRICT",
            name="fk_order_items_sku_product",
        ),
        CheckConstraint("quantity BETWEEN 1 AND 999", name="ck_order_item_quantity"),
        CheckConstraint("unit_price >= 0 AND line_amount = unit_price * quantity", name="ck_order_item_amount"),
        CheckConstraint("jsonb_typeof(specifications) = 'object'", name="ck_order_item_specs"),
        {"comment": "订单明细快照，后续退款与评价的稳定标识"},
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), comment="所属订单")
    product_id: Mapped[UUID] = mapped_column(comment="原商品标识，不用于读取历史价格")
    sku_id: Mapped[UUID] = mapped_column(comment="原稳定 SKU 标识")
    product_name: Mapped[str] = mapped_column(String(200), comment="成交商品名称")
    goods_sn: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None, comment="成交商品货号快照")
    goods_image_url: Mapped[str | None] = mapped_column(
        String(1000), nullable=True, default=None, comment="成交商品缩略图或原图快照路径"
    )
    sku_code: Mapped[str] = mapped_column(String(100), comment="成交 SKU 编码")
    points_earn_ratio_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(5, 4), default=Decimal("0.0000"), comment="下单冻结的分类成交赠分比率"
    )
    specifications: Mapped[dict[str, str]] = mapped_column(JSONB, comment="成交规格")
    quantity: Mapped[int] = mapped_column(Integer, comment="成交数量")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(15, 2), comment="成交单价")
    line_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), comment="成交行金额")
    price_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, comment="统一报价快照")
    commission_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, comment="下单冻结佣金来源快照")
    category_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, comment="分类链快照")
    brand_snapshot: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True, comment="品牌快照"
    )
    weight_grams: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="单件重量克数")
    product_revision: Mapped[int] = mapped_column(Integer, comment="成交商品资料版本")


class OrderEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_events"
    __table_args__ = (
        UniqueConstraint("order_id", "revision", name="uq_order_event_revision"),
        CheckConstraint("actor_type IN ('user', 'system', 'payment', 'admin')", name="ck_order_event_actor"),
        CheckConstraint(
            "to_status IN ('pending_payment', 'pending_meetup', 'paid', 'completed', 'cancelled')",
            name="ck_order_event_status",
        ),
        {"comment": "订单状态变更事实，与订单和库存同事务写入"},
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), comment="订单标识")
    revision: Mapped[int] = mapped_column(Integer, comment="对应订单版本")
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True, comment="原状态，创建为空")
    to_status: Mapped[str] = mapped_column(String(24), comment="目标状态")
    event_type: Mapped[str] = mapped_column(String(32), comment="订单状态事件类型")
    actor_type: Mapped[str] = mapped_column(String(16), comment="操作者类型")
    actor_id: Mapped[UUID | None] = mapped_column(nullable=True, comment="操作者用户 ID")
    operation_source: Mapped[str] = mapped_column(
        String(24), default="api", comment="触发来源：single/batch/excel_import/customer/system/api"
    )
    batch_id: Mapped[UUID | None] = mapped_column(nullable=True, default=None, comment="批量操作或导入批次 ID")
    reason: Mapped[str] = mapped_column(String(200), comment="状态变更原因")
