"""商品分类新增销售类型 purchase_mode（单件直购 / 正常物品）。

Revision ID: 20261225_07
Revises: 20261225_06
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261225_07"
down_revision = "20261225_06"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "product_categories",
        sa.Column(
            "purchase_mode",
            sa.String(length=24),
            nullable=False,
            server_default="single_direct",
            comment="分类商品销售类型：single_direct 单件直购 / normal_goods 正常物品",
        ),
    )
    op.create_check_constraint(
        "ck_product_category_purchase_mode",
        "product_categories",
        "purchase_mode IN ('single_direct', 'normal_goods')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_product_category_purchase_mode", "product_categories", type_="check")
    op.drop_column("product_categories", "purchase_mode")
