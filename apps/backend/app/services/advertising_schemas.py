"""广告分类与广告内容边界契约 Schema 与静态校验。"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.miniapp_paths import ALLOWED_MINIAPP_PATHS, validate_miniapp_path

AdLayoutType = Literal["carousel", "single", "grid"]
AdLinkType = Literal["none", "product", "category", "miniapp_page"]
AdAudienceType = Literal["all", "guest_only", "member_only"]
AdDeliveryStatus = Literal["live", "scheduled", "expired", "disabled", "target_invalid"]

_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


_validate_miniapp_path = validate_miniapp_path


class AdCategoryBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, description="广告分类名称")
    description: str = Field(default="", max_length=300, description="投放位置说明与使用提示")
    layout_type: AdLayoutType = Field(
        default="carousel", description="展示形态：carousel 轮播 / single 单图 / grid 宫格"
    )
    max_items: int = Field(default=5, ge=1, le=20, description="单次前台最多展示条数")
    recommended_width: int | None = Field(default=None, gt=0, le=10000, description="建议图片宽度，单位像素")
    recommended_height: int | None = Field(default=None, gt=0, le=10000, description="建议图片高度，单位像素")
    sort_order: int | None = Field(default=None, ge=0, le=1_000_000, description="排序权重，值越小越靠前，留空排最后")
    is_active: bool = Field(default=True, description="广告分类总开关")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("广告分类名称不能为空")
        return cleaned

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()


class AdCategoryCreate(AdCategoryBase):
    code: str = Field(min_length=2, max_length=64, description="前端调用唯一编码，如 home、mine")

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _CODE_PATTERN.fullmatch(cleaned):
            raise ValueError("编码须以小写字母开头，由 2 至 64 位小写字母、数字、下划线或短横线组成")
        return cleaned


class AdCategoryUpdate(AdCategoryBase):
    revision: int = Field(gt=0, description="当前编辑版本号")


class AdCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID = Field(description="广告分类唯一标识")
    code: str = Field(description="前端调用唯一编码")
    name: str = Field(description="广告分类名称")
    description: str = Field(description="投放位置说明与使用提示")
    layout_type: AdLayoutType = Field(description="展示形态")
    max_items: int = Field(description="单次前台最多展示条数")
    recommended_width: int | None = Field(default=None, description="建议图片宽度，单位像素")
    recommended_height: int | None = Field(default=None, description="建议图片高度，单位像素")
    sort_order: int | None = Field(default=None, description="排序权重")
    is_active: bool = Field(description="是否启用")
    revision: int = Field(description="编辑版本")
    ad_count: int = Field(default=0, ge=0, description="分类下总广告数")
    live_ad_count: int = Field(default=0, ge=0, description="分类下当前有效投放中的广告数")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="最近更新时间")


class AdInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: UUID = Field(description="所属广告分类唯一标识")
    title: str = Field(min_length=1, max_length=120, description="广告标题")
    subtitle: str | None = Field(default=None, max_length=120, description="可选副标题或角标")
    image_asset_id: UUID = Field(description="广告图片资产唯一标识")
    bg_color: str | None = Field(default=None, max_length=16, description="可选占位背景色（#RRGGBB）")
    link_type: AdLinkType = Field(default="none", description="跳转类型，默认无跳转")
    target_product_id: UUID | None = Field(default=None, description="绑定跳转商品标识")
    target_category_id: UUID | None = Field(default=None, description="绑定跳转商品分类标识")
    link_value: str | None = Field(default=None, max_length=500, description="小程序内部页面路径")
    audience_type: AdAudienceType = Field(default="all", description="定向展示人群")
    starts_at: datetime | None = Field(default=None, description="定时生效时间（UTC），留空立即生效")
    ends_at: datetime | None = Field(default=None, description="定时失效时间（UTC），留空长期有效")
    sort_order: int | None = Field(default=None, ge=0, le=1_000_000, description="排序权重，值越小越靠前，留空排最后")
    is_active: bool = Field(default=True, description="是否启用")
    remark: str = Field(default="", max_length=300, description="运营内部备注，不对外暴露")

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("广告标题不能为空")
        return cleaned

    @field_validator("subtitle")
    @classmethod
    def normalize_subtitle(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("bg_color")
    @classmethod
    def validate_bg_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _HEX_COLOR_PATTERN.fullmatch(cleaned):
            raise ValueError("背景色须为 6 位十六进制色值，例如 #253E77")
        return cleaned.upper()

    @field_validator("remark")
    @classmethod
    def strip_remark(cls, value: str) -> str:
        return value.strip()

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_schedule(cls, value: datetime | None) -> datetime | None:
        return _normalize_utc(value)

    @model_validator(mode="after")
    def validate_link_and_schedule(self) -> Self:
        if self.starts_at is not None and self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("定时失效时间必须晚于定时生效时间")
        raw_link = self.link_value.strip() if self.link_value is not None else None
        self.link_value = raw_link or None

        if self.link_type == "none":
            if self.target_product_id is not None or self.target_category_id is not None or self.link_value is not None:
                raise ValueError("无跳转广告不能填写跳转目标或路径")
        elif self.link_type == "product":
            if self.target_product_id is None:
                raise ValueError("跳转商品类型必须选择目标商品")
            if self.target_category_id is not None or self.link_value is not None:
                raise ValueError("跳转商品类型不能同时填写商品分类或小程序路径")
        elif self.link_type == "category":
            if self.target_category_id is None:
                raise ValueError("跳转商品分类类型必须选择目标分类")
            if self.target_product_id is not None or self.link_value is not None:
                raise ValueError("跳转商品分类类型不能同时填写商品或小程序路径")
        elif self.link_type == "miniapp_page":
            if self.link_value is None:
                raise ValueError("跳转小程序路径类型必须填写页面路径")
            if self.target_product_id is not None or self.target_category_id is not None:
                raise ValueError("跳转小程序路径类型不能同时绑定商品或商品分类")
            self.link_value = _validate_miniapp_path(self.link_value)
        return self


class AdUpdate(AdInput):
    revision: int = Field(gt=0, description="当前编辑版本号")


class AdRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(description="广告唯一标识")
    category_id: UUID = Field(description="所属广告分类唯一标识")
    category_code: str = Field(description="所属广告分类调用编码")
    category_name: str = Field(description="所属广告分类名称")
    category_is_active: bool = Field(description="所属广告分类当前是否启用")
    title: str = Field(description="广告标题")
    subtitle: str | None = Field(default=None, description="可选副标题")
    image_asset_id: UUID = Field(description="广告图片资产标识")
    image_url: str = Field(description="广告图片公开访问 URL")
    image_thumb_url: str | None = Field(default=None, description="广告图片缩略图 URL")
    image_width: int | None = Field(default=None, description="广告图片宽度，像素")
    image_height: int | None = Field(default=None, description="广告图片高度，像素")
    bg_color: str | None = Field(default=None, description="可选占位背景色")
    link_type: AdLinkType = Field(description="跳转类型")
    target_product_id: UUID | None = Field(default=None, description="绑定跳转商品标识")
    target_product_name: str | None = Field(default=None, description="绑定商品名称快照")
    target_category_id: UUID | None = Field(default=None, description="绑定跳转商品分类标识")
    target_category_name: str | None = Field(default=None, description="绑定商品分类名称")
    link_value: str | None = Field(default=None, description="小程序内部页面路径")
    audience_type: AdAudienceType = Field(description="定向展示人群")
    starts_at: datetime | None = Field(default=None, description="定时生效时间")
    ends_at: datetime | None = Field(default=None, description="定时失效时间")
    sort_order: int | None = Field(default=None, description="排序权重")
    is_active: bool = Field(description="人工启停状态")
    delivery_status: AdDeliveryStatus = Field(description="派生投放运行状态")
    invalid_reason: str | None = Field(default=None, description="目标或分类失效原因说明")
    remark: str = Field(description="运营内部备注")
    revision: int = Field(description="编辑版本")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="最近更新时间")


class PublicAdRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(description="广告唯一标识")
    title: str = Field(description="广告标题")
    subtitle: str | None = Field(default=None, description="可选副标题")
    image_url: str = Field(description="广告图片公开访问 URL")
    image_thumb_url: str | None = Field(default=None, description="广告图片缩略图 URL")
    image_width: int | None = Field(default=None, description="广告图片宽度，像素")
    image_height: int | None = Field(default=None, description="广告图片高度，像素")
    bg_color: str | None = Field(default=None, description="可选占位背景色")
    link_type: AdLinkType = Field(description="跳转类型")
    target_product_id: UUID | None = Field(default=None, description="绑定跳转商品标识")
    target_category_id: UUID | None = Field(default=None, description="绑定跳转商品分类标识")
    link_value: str | None = Field(default=None, description="小程序内部页面路径")


class PublicAdCategoryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="广告分类调用编码")
    name: str = Field(description="广告分类名称，未配置时为空字符串")
    layout_type: AdLayoutType = Field(description="展示形态")
    recommended_width: int | None = Field(default=None, description="建议图片宽度，单位像素")
    recommended_height: int | None = Field(default=None, description="建议图片高度，单位像素")
    items: list[PublicAdRead] = Field(default_factory=list, description="当前有效可投放的广告列表")


__all__ = [
    "ALLOWED_MINIAPP_PATHS",
    "AdAudienceType",
    "AdCategoryCreate",
    "AdCategoryRead",
    "AdCategoryUpdate",
    "AdDeliveryStatus",
    "AdInput",
    "AdLayoutType",
    "AdLinkType",
    "AdRead",
    "AdUpdate",
    "PublicAdCategoryRead",
    "PublicAdRead",
]
