"""Admin 只读查询模型：直接读取已提交商城事实，不参与领域写入。

列表按创建时间与主键稳定排序，刷新时重读 PostgreSQL；分页计数为读已提交隔离。
精确资源权限由 Router 声明；导出另需资源 export 权限并仅返回白名单 Schema。
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.datetime_utils import UTCDateTime
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.pagination import PageResult
from app.db.models.base import Base
from app.db.models.commerce_lifecycle import PaymentAttempt, ReconciliationRecord, RefundAttempt, RefundRequest
from app.db.models.distribution import (
    CommissionRecord,
    DurableTask,
    MemberProfile,
    WalletAccount,
    WalletLedger,
    WithdrawalRequest,
)
from app.db.models.identity import User
from app.db.models.order import Order
from app.domains.distribution import CommissionRead, MemberProfileRead, WalletAccountRead, WithdrawalRead
from app.domains.lifecycle import PaymentAttemptRead, ReconciliationRecordRead, RefundAttemptRead, RefundRequestRead
from app.domains.orders.schemas import AdminOrderSummary
from app.services.security_events import AuditCoordinator


class DurableTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(description="任务标识")
    task_type: str = Field(description="任务类型")
    business_key: str = Field(description="业务键")
    status: str = Field(description="任务状态: pending/running/succeeded/attention")
    available_at: datetime = Field(description="可用/计划执行时间")
    attempt_count: int = Field(description="尝试执行次数")
    failure_count: int = Field(description="失败次数")
    max_failures: int = Field(description="最大重试失败上限")
    revision: int = Field(description="版本号")
    completed_at: datetime | None = Field(default=None, description="完成时间")
    last_error_code: str | None = Field(default=None, description="最近错误代码")
    last_error_summary: str | None = Field(default=None, description="脱敏错误摘要")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")


class AdminWalletRead(WalletAccountRead):
    id: UUID = Field(description="钱包账户标识")
    user_id: UUID = Field(description="账户所属会员标识")


class WalletLedgerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(description="流水标识")
    wallet_id: UUID = Field(description="钱包标识")
    entry_type: str = Field(description="资金变动类型")
    amount: Decimal = Field(description="可用余额变化")
    frozen_delta: Decimal = Field(description="冻结余额变化")
    debt_delta: Decimal = Field(description="欠款变化")
    reference_type: str = Field(description="关联业务类型")
    reference_id: UUID = Field(description="关联业务标识")
    wallet_revision: int = Field(description="变动后钱包版本")
    balance_after: dict[str, object] = Field(description="变动后余额快照")
    created_at: datetime = Field(description="入账时间")


_LOCAL_PHONE_DIGITS_RE = re.compile(r"^[0-9]{1,20}$")
_E164_CALLING_CODE_PREFIX_REGEX = r"^\+(?:852|853|886|86|81|82|65|60|61|44|1)"


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class CommerceFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1, description="页码")
    page_size: int = Field(default=20, ge=1, le=100, description="每页数量")
    record_id: UUID | None = Field(default=None, description="记录标识，会员列表使用用户标识")
    user_id: UUID | None = Field(default=None, description="用户标识，佣金列表使用受益人标识")
    username: str | None = Field(default=None, min_length=1, max_length=100, description="用户名筛选")
    phone: str | None = Field(default=None, min_length=1, max_length=20, description="手机号筛选（不含国际区号前缀）")
    order_id: UUID | None = Field(default=None, description="订单标识")
    inviter_id: UUID | None = Field(default=None, description="直接推荐人标识")
    status: str | None = Field(default=None, min_length=1, max_length=32, description="状态代码")
    channel: Literal["wechat", "alipay"] | None = Field(default=None, description="支付渠道")
    product_type: Literal["physical", "virtual"] | None = Field(default=None, description="商品类型")
    wallet_type: Literal["commission", "consumption"] | None = Field(default=None, description="钱包轨道")
    task_type: str | None = Field(default=None, min_length=1, max_length=64, description="任务类型")
    business_key: str | None = Field(default=None, min_length=1, max_length=160, description="业务键")
    created_from: UTCDateTime | None = Field(default=None, description="创建时间起始（含，ISO 8601 带时区时间）")
    created_to: UTCDateTime | None = Field(default=None, description="创建时间截止（含，ISO 8601 带时区时间）")

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username_filter(cls, value: object) -> object:
        if isinstance(value, str):
            trimmed = value.strip()
            return trimmed or None
        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone_filter(cls, value: object) -> object:
        if isinstance(value, str):
            trimmed = value.strip()
            if not trimmed:
                return None
            if not _LOCAL_PHONE_DIGITS_RE.fullmatch(trimmed):
                raise ValueError("手机号仅需输入数字号码，无需区号前缀")
            return trimmed
        return value

    @model_validator(mode="after")
    def validate_created_range(self) -> Self:
        if self.created_from is not None and self.created_to is not None and self.created_from > self.created_to:
            raise ValueError("结束时间不能早于开始时间")
        return self


class SelectedCommerceIds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[UUID] = Field(min_length=1, max_length=100, description="一至一百条选中记录，会员使用用户标识")

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("选中记录不能重复")
        return self


class CommerceExportRead(BaseModel):
    columns: list[str] = Field(description="白名单字段名称")
    rows: list[list[str]] = Field(description="按字段顺序序列化的记录，金额保留精度")


# 显式模型与输出白名单，禁止用户指定任意表、字段或 SQL。
_RESOURCES: dict[str, tuple[type[Base], type[BaseModel]]] = {
    "orders": (Order, AdminOrderSummary),
    "refunds": (RefundRequest, RefundRequestRead),
    "withdrawals": (WithdrawalRequest, WithdrawalRead),
    "payments": (PaymentAttempt, PaymentAttemptRead),
    "reconciliation-records": (ReconciliationRecord, ReconciliationRecordRead),
    "members": (MemberProfile, MemberProfileRead),
    "commissions": (CommissionRecord, CommissionRead),
    "wallets": (WalletAccount, AdminWalletRead),
    "refund-executions": (RefundAttempt, RefundAttemptRead),
    "durable-tasks": (DurableTask, DurableTaskRead),
}
_FILTERS = {
    "orders": {"user_id": "user_id", "status": "status", "product_type": "product_type"},
    "refunds": {"user_id": "user_id", "order_id": "order_id", "status": "status"},
    "withdrawals": {"user_id": "user_id", "status": "status"},
    "payments": {"user_id": "user_id", "order_id": "order_id", "status": "status", "channel": "channel"},
    "reconciliation-records": {"status": "status", "channel": "channel"},
    "members": {"user_id": "user_id", "inviter_id": "inviter_id"},
    "commissions": {"user_id": "beneficiary_user_id", "order_id": "order_id", "status": "status"},
    "wallets": {"user_id": "user_id", "wallet_type": "wallet_type"},
    "refund-executions": {"order_id": "order_id", "status": "status", "channel": "channel"},
    "durable-tasks": {"status": "status", "task_type": "task_type", "business_key": "business_key"},
}


_TIME_RANGE_FILTERS: dict[str, str] = {
    "orders": "created_at",
}
_USER_LOOKUP_FILTERS: dict[str, str] = {
    "orders": "user_id",
}


class CommerceReportingService:
    def __init__(self, session: AsyncSession, audit: AuditCoordinator) -> None:
        self.session = session
        self.audit = audit

    async def page[T: BaseModel](self, resource: str, schema: type[T], filters: CommerceFilters) -> PageResult[T]:
        if resource not in _RESOURCES:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="不支持的查询资源类型")
        model, expected_schema = _RESOURCES[resource]
        if schema is not expected_schema:
            raise ValueError("查询输出契约不匹配")
        predicates: list[ColumnElement[bool]] = []
        user_predicates: list[ColumnElement[bool]] = []
        for name, value in filters.model_dump(exclude_none=True).items():
            if name in {"page", "page_size"}:
                continue
            if name in {"created_from", "created_to"}:
                time_column = _TIME_RANGE_FILTERS.get(resource)
                if time_column is None:
                    raise AppException(
                        status_code=422, code=ErrorCode.VALIDATION_ERROR, message="此列表不支持该筛选条件"
                    )
                column_attr = getattr(model, time_column)
                predicates.append(column_attr >= value if name == "created_from" else column_attr <= value)
                continue
            if name in {"username", "phone"}:
                if resource not in _USER_LOOKUP_FILTERS:
                    raise AppException(
                        status_code=422, code=ErrorCode.VALIDATION_ERROR, message="此列表不支持该筛选条件"
                    )
                escaped = _escape_like(str(value))
                if name == "username":
                    user_predicates.append(User.username.ilike(f"%{escaped}%", escape="\\"))
                else:
                    local_phone = func.regexp_replace(User.phone_e164, _E164_CALLING_CODE_PREFIX_REGEX, "")
                    user_predicates.append(User.phone_e164.is_not(None))
                    user_predicates.append(local_phone.ilike(f"%{escaped}%", escape="\\"))
                continue
            column = (
                ("user_id" if resource == "members" else "id") if name == "record_id" else _FILTERS[resource].get(name)
            )
            if column is None:
                raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="此列表不支持该筛选条件")
            predicates.append(getattr(model, column) == value)
        if user_predicates:
            user_column = getattr(model, _USER_LOOKUP_FILTERS[resource])
            predicates.append(user_column.in_(select(User.id).where(*user_predicates)))
        total = int(await self.session.scalar(select(func.count()).select_from(model).where(*predicates)) or 0)
        rows = await self.session.scalars(
            select(model)
            .where(*predicates)
            .order_by(getattr(model, "id").desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        return PageResult[T].create(
            items=[schema.model_validate(row) for row in rows],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def export(self, resource: str, selection: SelectedCommerceIds) -> CommerceExportRead:
        async def operation() -> CommerceExportRead:
            model, schema = _RESOURCES[resource]
            key = getattr(model, "user_id" if resource == "members" else "id")
            rows = list(await self.session.scalars(select(model).where(key.in_(selection.ids)).order_by(key)))
            if len(rows) != len(selection.ids):
                raise AppException(
                    status_code=409, code=ErrorCode.STATE_CONFLICT, message="部分选中记录已不存在，请刷新后重新选择"
                )
            columns = list(schema.model_fields)
            values = [schema.model_validate(row).model_dump(mode="json") for row in rows]
            return CommerceExportRead(
                columns=columns, rows=[["" if row[c] is None else str(row[c]) for c in columns] for row in values]
            )

        return await self.audit.execute(
            action=f"commerce.{resource}.export",
            target_type=resource,
            target_id=None,
            changed_fields={"record_ids": [str(item) for item in selection.ids], "record_count": len(selection.ids)},
            operation=operation,
        )

    async def ledgers(self, wallet_id: UUID, page: int, page_size: int) -> PageResult[WalletLedgerRead]:
        if await self.session.get(WalletAccount, wallet_id) is None:
            raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="钱包不存在")
        predicate = WalletLedger.wallet_id == wallet_id
        total = int(await self.session.scalar(select(func.count()).select_from(WalletLedger).where(predicate)) or 0)
        rows = await self.session.scalars(
            select(WalletLedger)
            .where(predicate)
            .order_by(WalletLedger.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return PageResult[WalletLedgerRead].create(
            items=[WalletLedgerRead.model_validate(row) for row in rows], total=total, page=page, page_size=page_size
        )
