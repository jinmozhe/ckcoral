"""阶段 3：新增积分规则表 points_rules 与交易后公开反馈表 customer_feedbacks。

Revision ID: 20261225_03
Revises: 20261225_02
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261225_03"
down_revision = "20261225_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "points_rules",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("code", sa.String(length=48), nullable=False, comment="唯一规则业务编码"),
        sa.Column("name", sa.String(length=100), nullable=False, comment="规则名称"),
        sa.Column("direction", sa.String(length=16), nullable=False, comment="积分方向：credit 增加 / debit 扣减"),
        sa.Column(
            "default_points",
            sa.Integer(),
            nullable=False,
            comment="默认积分数（固定事件如注册奖励使用）",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, comment="是否启用"),
        sa.Column("description", sa.String(length=300), nullable=False, comment="规则说明"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="编辑乐观锁版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9_]{1,47}$'", name="ck_points_rules_code"),
        sa.CheckConstraint("direction IN ('credit', 'debit')", name="ck_points_rules_direction"),
        sa.CheckConstraint("default_points >= 0", name="ck_points_rules_default_points"),
        sa.CheckConstraint("revision > 0", name="ck_points_rules_revision"),
        sa.PrimaryKeyConstraint("id", name="pk_points_rules"),
        sa.UniqueConstraint("code", name="uq_points_rules_code"),
        comment="积分业务规则配置（注册、下单抵扣、成交赠分、取消返分、人工调分）",
    )

    op.create_table(
        "customer_feedbacks",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("user_id", sa.Uuid(), nullable=False, comment="提交会员 ID"),
        sa.Column("author_name_snapshot", sa.String(length=100), nullable=False, comment="提交时的会员用户名快照"),
        sa.Column("content", sa.Text(), nullable=False, comment="反馈正文"),
        sa.Column(
            "image_asset_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="反馈附图资产 UUID 字符串数组",
        ),
        sa.Column("is_visible", sa.Boolean(), nullable=False, comment="是否在前台公开展示"),
        sa.Column("admin_reply", sa.Text(), nullable=True, comment="官方客服回复"),
        sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True, comment="官方回复时间（UTC）"),
        sa.Column("replied_by_id", sa.Uuid(), nullable=True, comment="回复管理员 ID"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="编辑乐观锁版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_customer_feedbacks_user", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["replied_by_id"], ["admins.id"], name="fk_customer_feedbacks_replied_by", ondelete="SET NULL"
        ),
        sa.CheckConstraint("length(btrim(content)) > 0", name="ck_customer_feedbacks_content"),
        sa.CheckConstraint("jsonb_typeof(image_asset_ids) = 'array'", name="ck_customer_feedbacks_images"),
        sa.CheckConstraint("revision > 0", name="ck_customer_feedbacks_revision"),
        sa.PrimaryKeyConstraint("id", name="pk_customer_feedbacks"),
        comment="已成交会员交易后公开反馈板",
    )
    op.create_index("ix_customer_feedbacks_visible_id", "customer_feedbacks", ["is_visible", "id"], unique=False)
    op.create_index("ix_customer_feedbacks_user", "customer_feedbacks", ["user_id", "id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_customer_feedbacks_user", table_name="customer_feedbacks")
    op.drop_index("ix_customer_feedbacks_visible_id", table_name="customer_feedbacks")
    op.drop_table("customer_feedbacks")
    op.drop_table("points_rules")
