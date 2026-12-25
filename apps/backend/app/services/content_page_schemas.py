"""独立单页与协议内容（content_pages）请求与响应 Schema。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ContentPageCategory = Literal["legal", "membership", "help", "general"]
ContentPageFormat = Literal["page_html_v1"]


class PublicContentPageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    slug: str
    category_code: ContentPageCategory
    title: str
    version: int
    sort_order: int | None
    updated_at: datetime


class PublicContentPageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    slug: str
    category_code: ContentPageCategory
    title: str
    content_format: ContentPageFormat
    content_html: str
    version: int
    updated_at: datetime


class ContentPageListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    slug: str
    category_code: ContentPageCategory
    title: str
    content_format: ContentPageFormat
    plain_text_preview: str
    version: int
    sort_order: int | None
    is_active: bool
    remark: str
    revision: int
    created_at: datetime
    updated_at: datetime


class ContentPageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    slug: str
    category_code: ContentPageCategory
    title: str
    content_format: ContentPageFormat
    content_html: str
    version: int
    sort_order: int | None
    is_active: bool
    remark: str
    revision: int
    created_at: datetime
    updated_at: datetime


class ContentPageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(
        min_length=2,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_-]{1,63}$",
        description="全站唯一单页路径别名（如 term），创建后不可修改",
    )
    category_code: ContentPageCategory = Field(default="general", description="单页分类编码")
    title: str = Field(min_length=1, max_length=150, description="单页标题")
    content_html: str = Field(default="", max_length=50_000, description="受限 HTML 正文")
    sort_order: int | None = Field(default=None, ge=0, description="排序权重，值越小越靠前，空则自动排最后")
    is_active: bool = Field(default=True, description="启用状态")
    remark: str = Field(default="", max_length=300, description="运营内部备注")

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("title", "remark")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class ContentPageUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(gt=0, description="编辑乐观锁版本号")
    category_code: ContentPageCategory = Field(description="单页分类编码")
    title: str = Field(min_length=1, max_length=150, description="单页标题")
    content_html: str = Field(default="", max_length=50_000, description="受限 HTML 正文")
    sort_order: int | None = Field(default=None, ge=0, description="排序权重，值越小越靠前，空则自动排最后")
    is_active: bool = Field(description="启用状态")
    remark: str = Field(default="", max_length=300, description="运营内部备注")

    @field_validator("title", "remark")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


__all__ = [
    "ContentPageCategory",
    "ContentPageCreate",
    "ContentPageFormat",
    "ContentPageListItem",
    "ContentPageRead",
    "ContentPageUpdate",
    "PublicContentPageRead",
    "PublicContentPageSummary",
]
