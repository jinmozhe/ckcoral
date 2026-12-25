"""CK Coral 阶段 4 Schema：Excel 商品两阶段导入、订单防错列导出回导、新单提醒与直购销量看板。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ExcelBatchKind = Literal["goods_import", "orders_import"]
ExcelBatchStatus = Literal["previewed", "committed", "expired", "failed"]
ExcelPreviewRowStatus = Literal["ready", "skip", "invalid"]
ExcelCommitRowStatus = Literal["pending", "succeeded", "skipped", "failed"]
SalesGranularity = Literal["day", "week"]


class GoodsExcelPreviewRowRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int
    sn: str
    name: str
    category_name: str
    category_id: UUID | None
    price: Decimal | None
    market_price: Decimal | None
    batch_code: str | None
    image_count: int
    has_video: bool
    preview_status: ExcelPreviewRowStatus
    message: str


class GoodsExcelPreviewRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    template_version: str
    original_filename: str
    batch_code: str | None
    total_rows: int
    valid_rows: int
    invalid_rows: int
    warnings: list[str]
    rows: list[GoodsExcelPreviewRowRead]


class ExcelCommitRowRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int
    business_key: str
    commit_status: ExcelCommitRowStatus
    target_entity_id: UUID | None
    message: str


class ExcelBatchCommitOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    kind: ExcelBatchKind
    status: ExcelBatchStatus
    total_rows: int
    succeeded_rows: int
    skipped_rows: int
    failed_rows: int
    committed_at: datetime
    rows: list[ExcelCommitRowRead]


class OrderExcelPreviewRowRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int
    order_no: str
    order_id: UUID | None
    current_status: str | None
    target_status: str | None
    member_level_column_value: str | None
    estimated_points_change: int
    will_relist_product: bool | None
    admin_remark_update: str | None
    preview_status: ExcelPreviewRowStatus
    message: str


class OrderExcelPreviewRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    template_version: str
    original_filename: str
    total_rows: int
    valid_rows: int
    skip_rows: int
    invalid_rows: int
    warnings: list[str]
    rows: list[OrderExcelPreviewRowRead]


class ExcelBatchHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    kind: ExcelBatchKind
    status: ExcelBatchStatus
    template_version: str
    original_filename: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    succeeded_rows: int
    skipped_rows: int
    failed_rows: int
    committed_at: datetime | None
    created_at: datetime


class DirectOrderNoticeCountRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_pending_count: int = Field(ge=0, description="自当前管理员上次确认已读以来新增的待交易直购单数")
    total_pending_count: int = Field(ge=0, description="全站当前全部待交易直购单数")
    last_read_at: datetime | None = Field(description="当前管理员最近一次标记已读的时间")
    latest_order_at: datetime | None = Field(description="最新待交易直购单下单时间")


class DirectOrderMarkReadOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    last_read_at: datetime
    total_pending_count: int


class DirectSalesBucketRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket_label: str
    completed_count: int
    completed_amount: Decimal
    pending_count: int
    pending_amount: Decimal
    cancelled_count: int


class DirectSalesDashboardRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    granularity: SalesGranularity
    days: int
    currency: Literal["HKD"] = "HKD"
    completed_count_sum: int
    completed_amount_sum: Decimal
    pending_count_sum: int
    pending_amount_sum: Decimal
    cancelled_count_sum: int
    buckets: list[DirectSalesBucketRead]


__all__ = [
    "DirectOrderMarkReadOut",
    "DirectOrderNoticeCountRead",
    "DirectSalesBucketRead",
    "DirectSalesDashboardRead",
    "ExcelBatchCommitOut",
    "ExcelBatchHistoryRead",
    "ExcelBatchKind",
    "ExcelBatchStatus",
    "ExcelCommitRowRead",
    "ExcelCommitRowStatus",
    "ExcelPreviewRowStatus",
    "GoodsExcelPreviewRead",
    "GoodsExcelPreviewRowRead",
    "OrderExcelPreviewRead",
    "OrderExcelPreviewRowRead",
    "SalesGranularity",
]
