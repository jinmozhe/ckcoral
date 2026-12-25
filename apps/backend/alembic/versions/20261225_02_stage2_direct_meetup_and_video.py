"""阶段 2：商品视频与四态批次封存、扩展分类与分类积分比率、直购当面交收订单及积分账本关联列。

Revision ID: 20261225_02
Revises: 20261225_01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261225_02"
down_revision = "20261225_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. 商品分类扩展：别名与成交赠分比率
    op.add_column(
        "product_categories", sa.Column("slug", sa.String(length=64), nullable=True, comment="可选分类路径别名")
    )
    op.add_column(
        "product_categories",
        sa.Column(
            "points_earn_ratio",
            sa.Numeric(precision=5, scale=4),
            nullable=False,
            server_default="0.0000",
            comment="成交现金换积分比率，如 0.1000 表示每元赠 0.1 分",
        ),
    )
    op.create_check_constraint(
        "ck_product_category_points_ratio",
        "product_categories",
        "points_earn_ratio >= 0 AND points_earn_ratio <= 10",
    )
    op.create_index(
        "uq_product_categories_slug",
        "product_categories",
        ["slug"],
        unique=True,
        postgresql_where=sa.text("slug IS NOT NULL"),
    )

    # 2. 商品扩展分类表
    op.create_table(
        "product_extra_categories",
        sa.Column("product_id", sa.Uuid(), nullable=False, comment="商品 ID"),
        sa.Column("category_id", sa.Uuid(), nullable=False, comment="扩展分类 ID"),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name="fk_product_extra_categories_product", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["product_categories.id"], name="fk_product_extra_categories_category", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("product_id", "category_id", name="pk_product_extra_categories"),
        comment="商品扩展分类多对多关联，主分类仍位于 products.category_id",
    )
    op.create_index("ix_product_extra_categories_category", "product_extra_categories", ["category_id"], unique=False)

    # 3. 商品主档扩展：货号、视频资产、销售模式与四态批次封存
    op.add_column(
        "products", sa.Column("sn", sa.String(length=64), nullable=True, comment="业务货号，用于直购展示与搜索")
    )
    op.add_column(
        "products",
        sa.Column(
            "sale_mode",
            sa.String(length=24),
            nullable=False,
            server_default="direct_meetup",
            comment="销售模式：direct_meetup 单件直购 / standard_commerce 标准电商",
        ),
    )
    op.add_column(
        "products",
        sa.Column("video_asset_id", sa.Uuid(), nullable=True, comment="可选商品展示视频资产 ID"),
    )
    op.add_column(
        "products",
        sa.Column(
            "is_batch_sealed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="批次封存锁：封存后不随整批开售或取消自动重新上架",
        ),
    )
    op.add_column("products", sa.Column("batch_code", sa.String(length=64), nullable=True, comment="所属备货批次编号"))
    op.add_column(
        "products",
        sa.Column(
            "is_sold_out",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="单件直购已成交终态标记，成交后永不重新上架",
        ),
    )
    op.create_foreign_key(
        "fk_products_video_asset",
        "products",
        "assets",
        ["video_asset_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_products_sale_mode",
        "products",
        "sale_mode IN ('direct_meetup', 'standard_commerce')",
    )
    op.create_index("ix_products_sn", "products", ["sn"], unique=False)
    op.create_index(
        "ix_products_sale_batch",
        "products",
        ["sale_mode", "is_batch_sealed", "is_sold_out", "status"],
        unique=False,
    )

    # 4. 订单与明细、事件扩展：多币种 HKD/CNY、order_mode 与当面交收拆分列
    op.add_column("orders", sa.Column("order_no", sa.String(length=40), nullable=True, comment="业务可读订单号"))
    op.add_column(
        "orders",
        sa.Column(
            "order_mode",
            sa.String(length=24),
            nullable=False,
            server_default="standard_commerce",
            comment="订单模式：standard_commerce 标准电商 / direct_meetup 单件直购当面交收",
        ),
    )
    op.add_column(
        "orders",
        sa.Column("original_amount", sa.Numeric(precision=15, scale=2), nullable=True, comment="商品原价总额（折前）"),
    )
    op.add_column(
        "orders",
        sa.Column(
            "rank_discount_amount",
            sa.Numeric(precision=15, scale=2),
            nullable=False,
            server_default="0.00",
            comment="会员等级优惠金额",
        ),
    )
    op.add_column(
        "orders",
        sa.Column("points_used", sa.Integer(), nullable=False, server_default="0", comment="下单自动抵扣积分数"),
    )
    op.add_column(
        "orders",
        sa.Column(
            "points_discount_amount",
            sa.Numeric(precision=15, scale=2),
            nullable=False,
            server_default="0.00",
            comment="积分抵扣金额",
        ),
    )
    op.add_column("orders", sa.Column("cancelled_by_id", sa.Uuid(), nullable=True, comment="客服取消经办管理员"))
    op.add_column(
        "orders",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True, comment="线下当面交收完成时间（UTC）"),
    )
    op.add_column("orders", sa.Column("completed_by_id", sa.Uuid(), nullable=True, comment="当面成交确认经办管理员"))
    op.add_column(
        "orders",
        sa.Column(
            "admin_remark",
            sa.String(length=500),
            nullable=False,
            server_default="",
            comment="运营内部备注，修改不影响金额状态",
        ),
    )
    op.create_unique_constraint("uq_orders_order_no", "orders", ["order_no"])
    op.create_foreign_key(
        "fk_orders_cancelled_by", "orders", "admins", ["cancelled_by_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_foreign_key(
        "fk_orders_completed_by", "orders", "admins", ["completed_by_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_orders_mode_status", "orders", ["order_mode", "status", "id"], unique=False)

    op.drop_constraint("ck_order_status", "orders", type_="check")
    op.create_check_constraint(
        "ck_order_status",
        "orders",
        "status IN ('pending_payment', 'pending_meetup', 'paid', 'completed', 'cancelled')",
    )
    op.create_check_constraint("ck_order_mode", "orders", "order_mode IN ('standard_commerce', 'direct_meetup')")
    op.drop_constraint("ck_order_currency", "orders", type_="check")
    op.create_check_constraint("ck_order_currency", "orders", "currency IN ('HKD', 'CNY')")
    op.drop_constraint("ck_order_amounts", "orders", type_="check")
    op.create_check_constraint(
        "ck_order_amounts",
        "orders",
        "items_amount >= 0 AND freight_amount >= 0 AND points_discount_amount >= 0 AND rank_discount_amount >= 0 "
        "AND points_used >= 0 AND total_amount >= 0 AND ("
        "(order_mode = 'standard_commerce' AND total_amount = items_amount + freight_amount) OR "
        "(order_mode = 'direct_meetup' AND total_amount = items_amount - points_discount_amount + freight_amount)"
        ")",
    )
    op.drop_constraint("ck_order_address_snapshot", "orders", type_="check")
    op.create_check_constraint(
        "ck_order_address_snapshot",
        "orders",
        "(order_mode = 'direct_meetup' AND (address_snapshot IS NULL OR jsonb_typeof(address_snapshot) = 'object')) OR "
        "(order_mode = 'standard_commerce' AND product_type = 'physical' AND address_snapshot IS NOT NULL AND jsonb_typeof(address_snapshot) = 'object') OR "
        "(order_mode = 'standard_commerce' AND product_type = 'virtual' AND address_snapshot IS NULL)",
    )
    op.create_check_constraint(
        "ck_order_completed_fact",
        "orders",
        "(status = 'completed' AND completed_at IS NOT NULL) OR (status <> 'completed' AND completed_at IS NULL)",
    )

    op.add_column("order_items", sa.Column("goods_sn", sa.String(length=64), nullable=True, comment="成交商品货号快照"))
    op.add_column(
        "order_items",
        sa.Column("goods_image_url", sa.String(length=1000), nullable=True, comment="成交商品缩略图或原图快照路径"),
    )
    op.add_column(
        "order_items",
        sa.Column(
            "points_earn_ratio_snapshot",
            sa.Numeric(precision=5, scale=4),
            nullable=False,
            server_default="0.0000",
            comment="下单冻结的分类成交赠分比率",
        ),
    )

    op.add_column(
        "order_events",
        sa.Column(
            "operation_source",
            sa.String(length=24),
            nullable=False,
            server_default="api",
            comment="触发来源：single/batch/excel_import/customer/system/api",
        ),
    )
    op.add_column("order_events", sa.Column("batch_id", sa.Uuid(), nullable=True, comment="批量操作或导入批次 ID"))
    op.drop_constraint("ck_order_event_status", "order_events", type_="check")
    op.create_check_constraint(
        "ck_order_event_status",
        "order_events",
        "to_status IN ('pending_payment', 'pending_meetup', 'paid', 'completed', 'cancelled')",
    )

    # 5. 积分账本关联列
    op.add_column(
        "points_ledgers", sa.Column("rule_code", sa.String(length=48), nullable=True, comment="积分规则业务编码")
    )
    op.add_column("points_ledgers", sa.Column("order_id", sa.Uuid(), nullable=True, comment="关联订单 ID"))
    op.add_column(
        "points_ledgers", sa.Column("balance_after", sa.BigInteger(), nullable=True, comment="本笔变动后可用积分结余")
    )
    op.add_column(
        "points_ledgers", sa.Column("operator_id", sa.Uuid(), nullable=True, comment="后台人工调分或成交经办管理员")
    )
    op.create_foreign_key(
        "fk_points_ledgers_order", "points_ledgers", "orders", ["order_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_foreign_key(
        "fk_points_ledgers_operator", "points_ledgers", "admins", ["operator_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index(
        "ix_points_ledger_order",
        "points_ledgers",
        ["order_id"],
        unique=False,
        postgresql_where=sa.text("order_id IS NOT NULL"),
    )
    op.drop_constraint("ck_points_ledger_source", "points_ledgers", type_="check")
    op.create_check_constraint(
        "ck_points_ledger_source",
        "points_ledgers",
        "source_type IN ('invite', 'order', 'refund', 'redemption', 'manual', 'register')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_points_ledger_source", "points_ledgers", type_="check")
    op.create_check_constraint(
        "ck_points_ledger_source",
        "points_ledgers",
        "source_type IN ('invite', 'order', 'refund', 'redemption', 'manual')",
    )
    op.drop_index("ix_points_ledger_order", table_name="points_ledgers")
    op.drop_constraint("fk_points_ledgers_operator", "points_ledgers", type_="foreignkey")
    op.drop_constraint("fk_points_ledgers_order", "points_ledgers", type_="foreignkey")
    op.drop_column("points_ledgers", "operator_id")
    op.drop_column("points_ledgers", "balance_after")
    op.drop_column("points_ledgers", "order_id")
    op.drop_column("points_ledgers", "rule_code")

    op.drop_constraint("ck_order_event_status", "order_events", type_="check")
    op.create_check_constraint(
        "ck_order_event_status", "order_events", "to_status IN ('pending_payment', 'paid', 'cancelled')"
    )
    op.drop_column("order_events", "batch_id")
    op.drop_column("order_events", "operation_source")

    op.drop_column("order_items", "points_earn_ratio_snapshot")
    op.drop_column("order_items", "goods_image_url")
    op.drop_column("order_items", "goods_sn")

    op.drop_constraint("ck_order_completed_fact", "orders", type_="check")
    op.drop_constraint("ck_order_address_snapshot", "orders", type_="check")
    op.create_check_constraint(
        "ck_order_address_snapshot",
        "orders",
        "(product_type = 'physical' AND address_snapshot IS NOT NULL AND jsonb_typeof(address_snapshot) = 'object') OR (product_type = 'virtual' AND address_snapshot IS NULL)",
    )
    op.drop_constraint("ck_order_amounts", "orders", type_="check")
    op.create_check_constraint(
        "ck_order_amounts",
        "orders",
        "items_amount >= 0 AND freight_amount >= 0 AND total_amount = items_amount + freight_amount",
    )
    op.drop_constraint("ck_order_currency", "orders", type_="check")
    op.create_check_constraint("ck_order_currency", "orders", "currency = 'CNY'")
    op.drop_constraint("ck_order_mode", "orders", type_="check")
    op.drop_constraint("ck_order_status", "orders", type_="check")
    op.create_check_constraint("ck_order_status", "orders", "status IN ('pending_payment', 'paid', 'cancelled')")
    op.drop_index("ix_orders_mode_status", table_name="orders")
    op.drop_constraint("fk_orders_completed_by", "orders", type_="foreignkey")
    op.drop_constraint("fk_orders_cancelled_by", "orders", type_="foreignkey")
    op.drop_constraint("uq_orders_order_no", "orders", type_="unique")
    op.drop_column("orders", "admin_remark")
    op.drop_column("orders", "completed_by_id")
    op.drop_column("orders", "completed_at")
    op.drop_column("orders", "cancelled_by_id")
    op.drop_column("orders", "points_discount_amount")
    op.drop_column("orders", "points_used")
    op.drop_column("orders", "rank_discount_amount")
    op.drop_column("orders", "original_amount")
    op.drop_column("orders", "order_mode")
    op.drop_column("orders", "order_no")

    op.drop_index("ix_products_sale_batch", table_name="products")
    op.drop_index("ix_products_sn", table_name="products")
    op.drop_constraint("ck_products_sale_mode", "products", type_="check")
    op.drop_constraint("fk_products_video_asset", "products", type_="foreignkey")
    op.drop_column("products", "is_sold_out")
    op.drop_column("products", "batch_code")
    op.drop_column("products", "is_batch_sealed")
    op.drop_column("products", "video_asset_id")
    op.drop_column("products", "sale_mode")
    op.drop_column("products", "sn")

    op.drop_index("ix_product_extra_categories_category", table_name="product_extra_categories")
    op.drop_table("product_extra_categories")

    op.drop_index("uq_product_categories_slug", table_name="product_categories")
    op.drop_constraint("ck_product_category_points_ratio", "product_categories", type_="check")
    op.drop_column("product_categories", "points_earn_ratio")
    op.drop_column("product_categories", "slug")
