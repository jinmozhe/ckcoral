"""允许管理员后台维护用户手机号来源 admin_managed。

Revision ID: 20261226_01
Revises: 20261225_08
"""

from __future__ import annotations

from alembic import op

revision = "20261226_01"
down_revision = "20261225_08"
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
    op.create_check_constraint(
        "ck_users_verified_phone",
        "users",
        _constraint("'wechat_phone_quick', 'tencent_sms', 'admin_managed'"),
    )


def downgrade() -> None:
    # 已存在 admin_managed 来源手机号时降级会失败，避免静默擦除或篡改来源。
    op.drop_constraint("ck_users_verified_phone", "users", type_="check")
    op.create_check_constraint(
        "ck_users_verified_phone",
        "users",
        _constraint("'wechat_phone_quick', 'tencent_sms'"),
    )
