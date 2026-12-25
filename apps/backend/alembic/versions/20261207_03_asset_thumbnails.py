"""Track derived thumbnails with their primary assets.

Revision ID: 20261207_03
Revises: 20261207_02
"""

import sqlalchemy as sa

from alembic import op

revision = "20261207_03"
down_revision = "20261207_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assets", sa.Column("thumb_file_key", sa.String(500), nullable=True, comment="派生缩略图存储键"))
    op.add_column("assets", sa.Column("thumb_url", sa.String(1000), nullable=True, comment="480px 以内缩略图地址"))
    op.add_column("assets", sa.Column("thumb_size", sa.BigInteger(), nullable=True, comment="缩略图字节数"))
    op.create_unique_constraint("uq_assets_thumb_file_key", "assets", ["thumb_file_key"])
    op.create_check_constraint(
        "ck_assets_thumbnail",
        "assets",
        "(thumb_file_key IS NULL AND thumb_url IS NULL AND thumb_size IS NULL) OR "
        "(thumb_file_key IS NOT NULL AND thumb_url IS NOT NULL AND thumb_size IS NOT NULL AND thumb_size > 0)",
    )


def downgrade() -> None:
    # Refuse to orphan files whose lifecycle depends on these columns.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM assets WHERE thumb_file_key IS NOT NULL) "
        "THEN RAISE EXCEPTION 'Remove derived assets through the asset service before downgrade'; "
        "END IF; END $$"
    )
    op.drop_constraint("ck_assets_thumbnail", "assets", type_="check")
    op.drop_constraint("uq_assets_thumb_file_key", "assets", type_="unique")
    op.drop_column("assets", "thumb_size")
    op.drop_column("assets", "thumb_url")
    op.drop_column("assets", "thumb_file_key")
