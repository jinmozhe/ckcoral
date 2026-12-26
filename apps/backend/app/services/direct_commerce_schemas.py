"""CK Coral 单件直购、视频展示、批次封存与当面交收 Schema 定义。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

DirectOrderStatus = Literal["pending_meetup", "completed", "cancelled"]
SaleMode = Literal["direct_meetup", "standard_commerce"]
CategoryPurchaseMode = Literal["single_direct", "normal_goods"]
OperationSource = Literal["single", "batch", "excel_import", "customer", "system", "api"]


class DirectProductCardRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    sn: str | None
    name: str
    category_id: UUID
    category_name: str
    purchase_mode: CategoryPurchaseMode = "single_direct"
    price: Decimal
    market_price: Decimal | None
    currency: Literal["HKD", "CNY"] = "HKD"
    thumb_url: str | None
    detail_image_url: str | None = None
    original_image_url: str | None
    has_video: bool
    video_url: str | None
    status: str
    is_batch_sealed: bool
    is_sold_out: bool
    batch_code: str | None
    available_stock: int
    can_buy: bool
    created_at: datetime


class DirectProductGalleryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    url: str
    detail_url: str | None = None
    thumb_url: str | None


class DirectProductDetailRead(DirectProductCardRead):
    description: str
    extra_category_ids: list[UUID]
    gallery: list[DirectProductGalleryItem]
    points_earn_ratio: Decimal


class DirectOrderCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID = Field(description="直购商品 ID")
    quantity: int = Field(default=1, ge=1, le=999, description="购买数量，单件直购分类固定为 1")
    request_id: UUID = Field(description="客户端生成的幂等请求 UUID")


class DirectOrderEventRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    revision: int
    from_status: str | None
    to_status: str
    event_type: str
    actor_type: str
    actor_id: UUID | None
    operation_source: str
    batch_id: UUID | None
    reason: str
    created_at: datetime


class DirectOrderRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    order_no: str | None
    user_id: UUID
    username: str
    phone_masked: str | None
    member_level_name: str | None
    status: DirectOrderStatus
    currency: Literal["HKD", "CNY"]
    original_amount: Decimal
    rank_discount_amount: Decimal
    items_amount: Decimal
    points_used: int
    points_discount_amount: Decimal
    freight_amount: Decimal
    total_amount: Decimal
    product_id: UUID | None
    goods_sn: str | None
    product_name: str | None
    goods_image_url: str | None
    purchase_mode: CategoryPurchaseMode = "single_direct"
    quantity: int = 1
    unit_price: Decimal
    points_earn_ratio: Decimal
    admin_remark: str
    completed_at: datetime | None
    completed_by_id: UUID | None
    cancelled_at: datetime | None
    cancelled_by_id: UUID | None
    cancel_reason: str | None
    revision: int
    created_at: datetime
    updated_at: datetime


class DirectOrderDetailRead(DirectOrderRead):
    events: list[DirectOrderEventRead]


class DirectOrderSummaryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_count: int
    pending_meetup_count: int
    completed_count: int
    cancelled_count: int
    original_amount_sum: Decimal
    rank_discount_sum: Decimal
    points_used_sum: int
    payable_amount_sum: Decimal
    completed_amount_sum: Decimal


class AdminDirectOrderPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[DirectOrderRead]
    page: int
    page_size: int
    total: int
    total_pages: int
    summary: DirectOrderSummaryRead


class DirectProductMetaUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(gt=0)
    sn: str | None = Field(default=None, max_length=64, description="商品货号")
    video_asset_id: UUID | None = Field(default=None, description="商品视频资产 ID（须为 product_video 场景）")
    extra_category_ids: list[UUID] = Field(default_factory=list, max_length=20, description="扩展分类 ID 列表")
    sale_mode: SaleMode = Field(default="direct_meetup")
    is_batch_sealed: bool = Field(default=False)
    batch_code: str | None = Field(default=None, max_length=64)

    @field_validator("sn", "batch_code")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CategoryPointsRatioUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(gt=0)
    slug: str | None = Field(default=None, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    points_earn_ratio: Decimal = Field(ge=Decimal("0"), le=Decimal("10"), description="成交现金换积分比率，如 0.1000")


class CategoryPointsRatioRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    slug: str | None
    points_earn_ratio: Decimal
    revision: int


class BatchSealIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_code: str | None = Field(
        default=None, max_length=64, description="可选仅封存指定批次；为空则封存全部未封存直购商品"
    )


class BatchSealOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sealed_count: int


class OpenSalePreviewRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eligible_count: int
    already_on_sale_count: int
    skipped_sealed_count: int
    skipped_reserved_count: int
    skipped_sold_out_count: int
    skipped_no_stock_count: int


class OpenSaleExecuteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_code: str | None = Field(default=None, max_length=64, description="可选仅开售指定批次编号")


class OpenSaleExecuteOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    published_count: int
    skipped_sealed_count: int
    skipped_reserved_count: int
    skipped_sold_out_count: int


class DirectOrderActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="", max_length=200)


class DirectOrderBatchActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_ids: list[UUID] = Field(min_length=1, max_length=100, description="1 至 100 个唯一订单 ID")
    reason: str = Field(default="", max_length=200)

    @field_validator("order_ids")
    @classmethod
    def unique_order_ids(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("批量订单 ID 不能重复")
        return value


class DirectOrderBatchItemResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID
    order_no: str | None
    outcome: Literal["succeeded", "skipped", "failed"]
    new_status: str | None
    points_changed: int = 0
    message: str


class DirectOrderBatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    succeeded_count: int
    skipped_count: int
    failed_count: int
    results: list[DirectOrderBatchItemResult]


class DirectOrderRemarkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(gt=0)
    admin_remark: str = Field(max_length=500)


class AdminDirectOrderFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: DirectOrderStatus | None = None
    keyword: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    tz_offset_minutes: int = Field(
        default=480, ge=-720, le=840, description="营业时区偏移分钟数，香港/北京时间默认 +480"
    )
