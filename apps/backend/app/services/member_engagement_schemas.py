"""CK Coral 阶段 3 请求与响应模型：积分规则、人工调分、会员直购摘要与公开反馈板。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.batch import VersionedTarget
from app.services.direct_commerce_schemas import DirectOrderRead

PointsRuleDirection = Literal["credit", "debit"]
ManualAdjustDirection = Literal["add", "reduce"]


class PointsRuleCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,47}$", description="唯一规则业务编码，如 register / direct_complete")
    name: str = Field(min_length=1, max_length=100, description="规则显示名称")
    direction: PointsRuleDirection = Field(description="积分变动方向：credit 增加 / debit 扣减")
    default_points: int = Field(ge=0, le=1_000_000, default=0, description="默认固定积分数")
    is_active: bool = Field(default=True, description="是否启用")
    description: str = Field(default="", max_length=300, description="规则说明")

    @field_validator("name", "description")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class PointsRuleUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=1, description="当前编辑乐观锁版本")
    name: str = Field(min_length=1, max_length=100, description="规则显示名称")
    direction: PointsRuleDirection = Field(description="积分变动方向")
    default_points: int = Field(ge=0, le=1_000_000, description="默认固定积分数")
    is_active: bool = Field(description="是否启用")
    description: str = Field(default="", max_length=300, description="规则说明")

    @field_validator("name", "description")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class PointsRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    code: str
    name: str
    direction: PointsRuleDirection
    default_points: int
    is_active: bool
    description: str
    revision: int
    created_at: datetime
    updated_at: datetime


class ManualPointsAdjustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(description="目标会员用户 ID")
    direction: ManualAdjustDirection = Field(description="调整方向：add 人工加分 / reduce 人工扣减")
    points: int = Field(ge=1, le=1_000_000, description="正整数变动积分数")
    rule_code: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z0-9_]{1,47}$",
        description="关联积分规则编码，不传时默认 manual_add 或 manual_reduce",
    )
    reason: str = Field(min_length=2, max_length=200, description="客服人工调分说明（必填，记入审计与流水）")
    request_id: UUID = Field(description="客户端幂等请求 UUID")

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("调分说明不能少于 2 个字符")
        return cleaned


class ManualPointsAdjustOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ledger_id: UUID
    user_id: UUID
    direction: ManualAdjustDirection
    available_delta: int
    balance_after: int
    rule_code: str
    created_at: datetime


class MemberDirectSummaryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    username: str
    display_name: str | None
    phone_e164: str | None
    available_points: int
    level_code: str | None
    level_name: str | None
    discount_factor: Decimal
    level_rank: int | None
    next_level_name: str | None
    next_level_threshold: Decimal | None
    completed_direct_count: int
    completed_direct_amount: Decimal
    amount_to_next_level: Decimal | None
    pending_order_count: int
    pending_original_amount: Decimal
    pending_member_discount_amount: Decimal
    pending_points_deducted: int
    pending_cash_payable_amount: Decimal
    recent_pending_orders: list[DirectOrderRead]


class MemberPointsLedgerRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    entry_type: str
    available_delta: int
    source_type: str
    rule_code: str | None
    rule_label: str
    order_id: UUID | None
    order_no: str | None
    balance_after: int | None
    created_at: datetime


class FeedbackImageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    url: str
    thumb_url: str | None = None


class FeedbackCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=2, max_length=2000, description="交易后反馈正文")
    image_asset_ids: list[UUID] = Field(default_factory=list, max_length=6, description="附图资产 UUID 列表，最多 6 张")

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("反馈内容不能少于 2 个字符")
        return cleaned

    @field_validator("image_asset_ids")
    @classmethod
    def unique_images(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("附图资产 ID 不能重复")
        return value


class PublicFeedbackRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    author_name: str
    content: str
    images: list[FeedbackImageRead]
    admin_reply: str | None
    replied_at: datetime | None
    created_at: datetime


class AdminFeedbackRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    user_id: UUID
    author_name: str
    content: str
    images: list[FeedbackImageRead]
    is_visible: bool
    admin_reply: str | None
    replied_at: datetime | None
    replied_by_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class FeedbackReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=1, description="当前编辑乐观锁版本")
    admin_reply: str | None = Field(default=None, max_length=2000, description="官方客服回复，传空则清空回复")

    @field_validator("admin_reply")
    @classmethod
    def clean_reply(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class FeedbackBatchVisibilityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targets: list[VersionedTarget] = Field(min_length=1, max_length=100, description="目标反馈与乐观锁版本")
    is_visible: bool = Field(description="目标可见状态：true 公开 / false 隐藏")


class FeedbackBatchDeleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targets: list[VersionedTarget] = Field(min_length=1, max_length=100, description="待永久删除的反馈与版本")


class FeedbackEligibilityRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_submit: bool
    completed_direct_count: int
    reason: str | None = None


__all__ = [
    "AdminFeedbackRead",
    "FeedbackBatchDeleteIn",
    "FeedbackBatchVisibilityIn",
    "FeedbackCreateIn",
    "FeedbackEligibilityRead",
    "FeedbackImageRead",
    "FeedbackReplyIn",
    "ManualAdjustDirection",
    "ManualPointsAdjustIn",
    "ManualPointsAdjustOut",
    "MemberDirectSummaryRead",
    "MemberPointsLedgerRead",
    "PointsRuleCreateIn",
    "PointsRuleDirection",
    "PointsRuleRead",
    "PointsRuleUpdateIn",
    "PublicFeedbackRead",
]
