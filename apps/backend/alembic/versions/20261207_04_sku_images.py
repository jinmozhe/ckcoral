"""Add protected SKU image references.

Revision ID: 20261207_04
Revises: 20261207_03
"""

import sqlalchemy as sa

from alembic import op

revision = "20261207_04"
down_revision = "20261207_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "product_skus",
        sa.Column("image_asset_id", sa.Uuid(), nullable=True, comment="可选 SKU 专属商品图片"),
    )
    op.create_foreign_key(
        "fk_product_skus_image_asset_id_assets",
        "product_skus",
        "assets",
        ["image_asset_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_product_skus_image_asset_id", "product_skus", ["image_asset_id"])


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM product_skus WHERE image_asset_id IS NOT NULL) "
        "THEN RAISE EXCEPTION 'Clear SKU image references before downgrade'; END IF; END $$"
    )
    op.drop_index("ix_product_skus_image_asset_id", table_name="product_skus")
    op.drop_constraint("fk_product_skus_image_asset_id_assets", "product_skus", type_="foreignkey")
    op.drop_column("product_skus", "image_asset_id")
