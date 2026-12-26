"""为统一文件资产表新增 1000x668 居中裁剪详情图变体列。

Revision ID: 20261226_02
Revises: 20261226_01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261226_02"
down_revision = "20261226_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "assets", sa.Column("detail_file_key", sa.String(length=500), nullable=True, comment="派生详情图存储键")
    )
    op.add_column(
        "assets",
        sa.Column("detail_url", sa.String(length=1000), nullable=True, comment="1000x668 等比例居中裁剪详情图地址"),
    )
    op.add_column("assets", sa.Column("detail_size", sa.BigInteger(), nullable=True, comment="详情图字节数"))
    op.create_unique_constraint("uq_assets_detail_file_key", "assets", ["detail_file_key"])
    op.create_check_constraint(
        "ck_assets_detail_variant",
        "assets",
        "(detail_file_key IS NULL AND detail_url IS NULL AND detail_size IS NULL) OR "
        "(detail_file_key IS NOT NULL AND detail_url IS NOT NULL AND detail_size IS NOT NULL AND detail_size > 0)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_assets_detail_variant", "assets", type_="check")
    op.drop_constraint("uq_assets_detail_file_key", "assets", type_="unique")
    op.drop_column("assets", "detail_size")
    op.drop_column("assets", "detail_url")
    op.drop_column("assets", "detail_file_key")
