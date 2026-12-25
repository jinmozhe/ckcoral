"""会员等级晋升条件与资格贡献事实新增购买数量（purchase_count）指标。

Revision ID: 20261225_08
Revises: 20261225_07
"""

from __future__ import annotations

from alembic import op

revision = "20261225_08"
down_revision = "20261225_07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_member_level_condition_metric", "member_level_conditions", type_="check")
    op.drop_constraint("ck_member_level_condition_threshold", "member_level_conditions", type_="check")
    op.create_check_constraint(
        "ck_member_level_condition_metric",
        "member_level_conditions",
        "metric IN ('consumption', 'invite_count', 'points', 'purchase_count')",
    )
    op.create_check_constraint(
        "ck_member_level_condition_threshold",
        "member_level_conditions",
        "(metric = 'consumption' AND amount_threshold IS NOT NULL AND amount_threshold >= 0 "
        "AND count_threshold IS NULL) OR "
        "(metric IN ('invite_count', 'points', 'purchase_count') AND count_threshold IS NOT NULL "
        "AND count_threshold >= 0 AND amount_threshold IS NULL)",
    )

    op.drop_constraint("ck_membership_qualification_metric", "membership_qualification_events", type_="check")
    op.create_check_constraint(
        "ck_membership_qualification_metric",
        "membership_qualification_events",
        "metric IN ('consumption', 'invite_count', 'points', 'purchase_count')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_membership_qualification_metric", "membership_qualification_events", type_="check")
    op.create_check_constraint(
        "ck_membership_qualification_metric",
        "membership_qualification_events",
        "metric IN ('consumption', 'invite_count', 'points')",
    )

    op.drop_constraint("ck_member_level_condition_threshold", "member_level_conditions", type_="check")
    op.drop_constraint("ck_member_level_condition_metric", "member_level_conditions", type_="check")
    op.create_check_constraint(
        "ck_member_level_condition_metric",
        "member_level_conditions",
        "metric IN ('consumption', 'invite_count', 'points')",
    )
    op.create_check_constraint(
        "ck_member_level_condition_threshold",
        "member_level_conditions",
        "(metric = 'consumption' AND amount_threshold IS NOT NULL AND amount_threshold >= 0 "
        "AND count_threshold IS NULL) OR "
        "(metric IN ('invite_count', 'points') AND count_threshold IS NOT NULL AND count_threshold >= 0 "
        "AND amount_threshold IS NULL)",
    )
