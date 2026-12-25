"""Persist consumer Native/H5 payment links.

Revision ID: 20261207_02
Revises: 20261207_01
"""

import sqlalchemy as sa

from alembic import op

revision = "20261207_02"
down_revision = "20261207_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payment_attempts", sa.Column("payment_url", sa.String(2048), nullable=True, comment="本人 Native/H5 支付地址")
    )


def downgrade() -> None:
    op.drop_column("payment_attempts", "payment_url")
