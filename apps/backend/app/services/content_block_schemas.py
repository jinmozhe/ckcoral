"""内容碎片（block）边界契约 Schema 与静态校验。"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.block_html import BLOCK_HTML_FORMAT, MAX_BLOCK_HTML_LENGTH

ContentBlockDeliveryStatus = Literal["live", "scheduled", "expired", "disabled"]
ContentBlockFormat = Literal["block_html_v1"]

_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class ContentBlockBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120, description="内容碎片名称")
    description: str = Field(default="", max_length=300, description="碎片用途与投放位置说明，仅后台可见")
    content_html: str = Field(
        min_length=1,
        max_length=MAX_BLOCK_HTML_LENGTH,
        description="碎片富文本 HTML 内容，支持纯文字、纯图片、图文混排与超链接",
    )
    is_active: bool = Field(default=True, description="是否启用")
    starts_at: datetime | None = Field(default=None, description="可选定时生效时间（UTC），留空立即生效")
    ends_at: datetime | None = Field(default=None, description="可选定时失效时间（UTC），留空长期有效")
    remark: str = Field(default="", max_length=300, description="运营内部备注，不对外暴露")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("内容碎片名称不能为空")
        return cleaned

    @field_validator("description", "remark")
    @classmethod
    def strip_optional_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("starts_at", "ends_at")
    @classmethod
    def ensure_utc(cls, value: datetime | None) -> datetime | None:
        return _normalize_utc(value)

    @model_validator(mode="after")
    def validate_schedule(self) -> Self:
        if self.starts_at is not None and self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("结束时间必须晚于开始时间")
        return self


class ContentBlockCreate(ContentBlockBase):
    code: str = Field(
        min_length=2,
        max_length=64,
        description="全站唯一调用编码，以小写字母开头，可包含小写字母、数字、下划线或短横线，创建后锁定不可改",
    )

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _CODE_PATTERN.fullmatch(cleaned):
            raise ValueError("编码须以小写字母开头，由 2 至 64 位小写字母、数字、下划线或短横线组成")
        return cleaned


class ContentBlockUpdate(ContentBlockBase):
    revision: int = Field(gt=0, description="当前编辑版本号")


class ContentBlockListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(description="内容碎片唯一标识")
    code: str = Field(description="全站唯一调用编码")
    name: str = Field(description="内容碎片名称")
    description: str = Field(description="碎片用途与投放位置说明")
    content_format: ContentBlockFormat = Field(default=BLOCK_HTML_FORMAT, description="内容格式版本标识")
    plain_text_preview: str = Field(description="内容纯文本摘要预览")
    image_count: int = Field(ge=0, description="内容中包含的图片数量")
    asset_count: int = Field(ge=0, description="关联的唯一图片资产数量")
    is_active: bool = Field(description="启用状态")
    delivery_status: ContentBlockDeliveryStatus = Field(description="当前派生运行状态")
    starts_at: datetime | None = Field(default=None, description="定时生效时间")
    ends_at: datetime | None = Field(default=None, description="定时失效时间")
    remark: str = Field(description="运营内部备注")
    revision: int = Field(description="编辑版本")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="最近更新时间")


class ContentBlockRead(ContentBlockListItem):
    content_html: str = Field(description="经服务端规范化后的安全 HTML 正文")


class PublicContentBlockRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="请求的内容碎片编码")
    exists: bool = Field(description="当前是否存在有效且在生效期内的碎片内容")
    content_format: ContentBlockFormat = Field(default=BLOCK_HTML_FORMAT, description="内容格式版本标识")
    content_html: str = Field(default="", description="公开渲染的安全 HTML 正文，未命中时为空字符串")
    updated_at: datetime | None = Field(default=None, description="最近更新时间，未命中时为空")


__all__ = [
    "ContentBlockCreate",
    "ContentBlockDeliveryStatus",
    "ContentBlockFormat",
    "ContentBlockListItem",
    "ContentBlockRead",
    "ContentBlockUpdate",
    "PublicContentBlockRead",
]
