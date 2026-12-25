"""CK Coral 阶段 3 扩展标准数据模型：积分规则（points_rules）与交易后公开反馈（customer_feedbacks）。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PointsRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "points_rules"
    __table_args__ = (
        UniqueConstraint("code", name="uq_points_rules_code"),
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{1,47}$'", name="ck_points_rules_code"),
        CheckConstraint("direction IN ('credit', 'debit')", name="ck_points_rules_direction"),
        CheckConstraint("default_points >= 0", name="ck_points_rules_default_points"),
        CheckConstraint("revision > 0", name="ck_points_rules_revision"),
        {"comment": "积分业务规则配置（注册、下单抵扣、成交赠分、取消返分、人工调分）"},
    )

    code: Mapped[str] = mapped_column(String(48), nullable=False, comment="唯一规则业务编码")
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="规则名称")
    direction: Mapped[str] = mapped_column(String(16), nullable=False, comment="积分方向：credit 增加 / debit 扣减")
    default_points: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="默认积分数（固定事件如注册奖励使用）"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="是否启用")
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="规则说明")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑乐观锁版本")


class CustomerFeedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customer_feedbacks"
    __table_args__ = (
        CheckConstraint("length(btrim(content)) > 0", name="ck_customer_feedbacks_content"),
        CheckConstraint("jsonb_typeof(image_asset_ids) = 'array'", name="ck_customer_feedbacks_images"),
        CheckConstraint("revision > 0", name="ck_customer_feedbacks_revision"),
        Index("ix_customer_feedbacks_visible_id", "is_visible", "id"),
        Index("ix_customer_feedbacks_user", "user_id", "id"),
        {"comment": "已成交会员交易后公开反馈板"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, comment="提交会员 ID"
    )
    author_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False, comment="提交时的会员用户名快照")
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="反馈正文")
    image_asset_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, comment="反馈附图资产 UUID 字符串数组"
    )
    is_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="是否在前台公开展示")
    admin_reply: Mapped[str | None] = mapped_column(Text, nullable=True, default=None, comment="官方客服回复")
    replied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="官方回复时间（UTC）"
    )
    replied_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admins.id", ondelete="SET NULL"), nullable=True, default=None, comment="回复管理员 ID"
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑乐观锁版本")


__all__ = ["CustomerFeedback", "PointsRule"]
