"""对齐阶段 1 至阶段 5 新增表公共列与订单演进列的列注释，确保 alembic check 零漂移。

Revision ID: 20261225_06
Revises: 20261225_05
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261225_06"
down_revision = "20261225_05"
branch_labels = None
depends_on = None

_NEW_TABLES = (
    "admin_order_notice_cursors",
    "content_pages",
    "customer_feedbacks",
    "excel_import_batches",
    "excel_import_rows",
    "legacy_id_mappings",
    "legacy_media_references",
    "legacy_order_archives",
    "points_rules",
)


def upgrade() -> None:
    for table in _NEW_TABLES:
        op.alter_column(
            table,
            "id",
            existing_type=sa.Uuid(),
            existing_nullable=False,
            comment=None,
            existing_comment="UUID v7 业务主键",
        )
        op.alter_column(
            table,
            "created_at",
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=False,
            comment=None,
            existing_comment="创建时间（UTC）",
        )
        op.alter_column(
            table,
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=False,
            comment=None,
            existing_comment="更新时间（UTC）",
        )

    op.alter_column(
        "orders",
        "currency",
        existing_type=sa.String(length=3),
        existing_nullable=False,
        comment="币种：HKD 或 CNY",
        existing_comment="币种",
    )
    op.alter_column(
        "orders",
        "items_amount",
        existing_type=sa.Numeric(precision=15, scale=2),
        existing_nullable=False,
        comment="商品折后金额",
        existing_comment="商品金额",
    )
    op.alter_column(
        "orders",
        "total_amount",
        existing_type=sa.Numeric(precision=15, scale=2),
        existing_nullable=False,
        comment="待交易或应付金额",
        existing_comment="应付金额",
    )


def downgrade() -> None:
    op.alter_column(
        "orders",
        "total_amount",
        existing_type=sa.Numeric(precision=15, scale=2),
        existing_nullable=False,
        comment="应付金额",
        existing_comment="待交易或应付金额",
    )
    op.alter_column(
        "orders",
        "items_amount",
        existing_type=sa.Numeric(precision=15, scale=2),
        existing_nullable=False,
        comment="商品金额",
        existing_comment="商品折后金额",
    )
    op.alter_column(
        "orders",
        "currency",
        existing_type=sa.String(length=3),
        existing_nullable=False,
        comment="币种",
        existing_comment="币种：HKD 或 CNY",
    )
    for table in reversed(_NEW_TABLES):
        op.alter_column(
            table,
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=False,
            comment="更新时间（UTC）",
            existing_comment=None,
        )
        op.alter_column(
            table,
            "created_at",
            existing_type=sa.DateTime(timezone=True),
            existing_nullable=False,
            comment="创建时间（UTC）",
            existing_comment=None,
        )
        op.alter_column(
            table,
            "id",
            existing_type=sa.Uuid(),
            existing_nullable=False,
            comment="UUID v7 业务主键",
            existing_comment=None,
        )
