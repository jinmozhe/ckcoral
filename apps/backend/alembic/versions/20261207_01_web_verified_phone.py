"""Allow Tencent SMS verified consumer phone identities.

Revision ID: 20261207_01
Revises: 20261120_01
"""

from alembic import op

revision = "20261207_01"
down_revision = "20261120_01"
branch_labels = None
depends_on = None


def _constraint(sources: str) -> str:
    return (
        "(phone_e164 IS NULL AND phone_verified_at IS NULL AND phone_verification_source IS NULL) OR "
        "(phone_e164 IS NOT NULL AND phone_verified_at IS NOT NULL AND "
        f"phone_verification_source IS NOT NULL AND phone_verification_source IN ({sources}) "
        "AND phone_e164 ~ '^\\+[1-9][0-9]{1,14}$')"
    )


def upgrade() -> None:
    op.drop_constraint("ck_users_verified_phone", "users", type_="check")
    op.create_check_constraint("ck_users_verified_phone", "users", _constraint("'wechat_phone_quick', 'tencent_sms'"))


def downgrade() -> None:
    # Existing SMS identities cause this constraint to fail; do not erase or relabel verified identities.
    op.drop_constraint("ck_users_verified_phone", "users", type_="check")
    op.create_check_constraint("ck_users_verified_phone", "users", _constraint("'wechat_phone_quick'"))
