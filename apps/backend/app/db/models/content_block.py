"""内容碎片（block）与图片资产关联数据模型。"""

from datetime import UTC, datetime
from uuid import UUID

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
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ContentBlock(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "content_blocks"
    __table_args__ = (
        UniqueConstraint("code", name="uq_content_blocks_code"),
        CheckConstraint("code ~ '^[a-z][a-z0-9_-]{1,63}$'", name="ck_content_blocks_code"),
        CheckConstraint("length(btrim(name)) > 0", name="ck_content_blocks_name"),
        CheckConstraint("content_format IN ('block_html_v1')", name="ck_content_blocks_format"),
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_content_blocks_schedule_range",
        ),
        CheckConstraint("revision > 0", name="ck_content_blocks_revision"),
        Index("ix_content_blocks_active_schedule", "is_active", "starts_at", "ends_at"),
        {"comment": "全站唯一编码内容碎片，支持纯文字、纯图片、图文混排及超链接，默认空表"},
    )

    code: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="全站唯一调用编码，如 home_notice，创建后锁定不可改"
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, comment="内容碎片名称")
    description: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", comment="碎片用途与投放位置说明，仅后台可见"
    )
    content_format: Mapped[str] = mapped_column(
        String(32), nullable=False, default="block_html_v1", comment="内容格式版本标识"
    )
    content_html: Mapped[str] = mapped_column(
        Text, nullable=False, default="", comment="经服务端 block_html_v1 净化规范化后的 HTML 正文"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="启用状态")
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="可选定时生效时间（UTC），空表示立即生效"
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="可选定时失效时间（UTC），空表示长期有效"
    )
    remark: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="运营内部备注，不对外暴露")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑版本")


class ContentBlockAsset(Base):
    __tablename__ = "content_block_assets"
    __table_args__ = (
        Index("ix_content_block_assets_asset_id", "asset_id"),
        {"comment": "内容碎片与图片资产引用关系，用于阻止误删正在使用的图片资产"},
    )

    block_id: Mapped[UUID] = mapped_column(
        ForeignKey("content_blocks.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        comment="所属内容碎片 ID",
    )
    asset_id: Mapped[UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT"),
        primary_key=True,
        nullable=False,
        comment="引用的图片资产 ID",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), comment="引用建立时间（UTC）"
    )
