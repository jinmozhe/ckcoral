"""彻底移除对外客户反馈表、反馈权限码及历史反馈迁移台账。

Revision ID: 20261226_03
Revises: 20261226_02
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261226_03"
down_revision = "20261226_02"
branch_labels = None
depends_on = None

_FEEDBACK_PERMISSION_CODES = ("feedbacks:read", "feedbacks:update", "feedbacks:delete")


def upgrade() -> None:
    # 1. 先清理角色权限关联，再删除反馈权限码定义
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN ("
            "SELECT id FROM permissions WHERE code IN ('feedbacks:read', 'feedbacks:update', 'feedbacks:delete')"
            ")"
        )
    )
    op.execute(
        sa.text("DELETE FROM permissions WHERE code IN ('feedbacks:read', 'feedbacks:update', 'feedbacks:delete')")
    )
    # 2. 清理历史反馈迁移映射与遗留反馈媒体台账
    op.execute(sa.text("DELETE FROM legacy_media_references WHERE entity_type = 'feedback'"))
    op.execute(sa.text("DELETE FROM legacy_id_mappings WHERE entity_type = 'feedback'"))
    # 3. 彻底删除客户反馈数据表
    op.drop_table("customer_feedbacks")


def downgrade() -> None:
    # 仅恢复表结构用于迁移链完整回退，已删除的业务数据须从备份恢复
    op.create_table(
        "customer_feedbacks",
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID v7"),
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
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间（UTC）",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间（UTC）",
        ),
        sa.CheckConstraint("length(btrim(content)) > 0", name="ck_customer_feedbacks_content"),
        sa.CheckConstraint("jsonb_typeof(image_asset_ids) = 'array'", name="ck_customer_feedbacks_images"),
        sa.CheckConstraint("revision > 0", name="ck_customer_feedbacks_revision"),
        sa.ForeignKeyConstraint(["replied_by_id"], ["admins.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        comment="已成交会员交易后公开反馈板",
    )
    op.create_index("ix_customer_feedbacks_user", "customer_feedbacks", ["user_id", "id"], unique=False)
    op.create_index("ix_customer_feedbacks_visible_id", "customer_feedbacks", ["is_visible", "id"], unique=False)
