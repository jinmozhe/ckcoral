"""独立单页与协议内容（content_pages）数据模型。"""

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ContentPage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "content_pages"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_content_pages_slug"),
        CheckConstraint("slug ~ '^[a-z][a-z0-9_-]{1,63}$'", name="ck_content_pages_slug"),
        CheckConstraint(
            "category_code IN ('legal', 'membership', 'help', 'general')",
            name="ck_content_pages_category",
        ),
        CheckConstraint("length(btrim(title)) > 0", name="ck_content_pages_title"),
        CheckConstraint("content_format IN ('page_html_v1')", name="ck_content_pages_format"),
        CheckConstraint("version > 0", name="ck_content_pages_version"),
        CheckConstraint("sort_order IS NULL OR sort_order >= 0", name="ck_content_pages_sort_order"),
        CheckConstraint("revision > 0", name="ck_content_pages_revision"),
        Index("ix_content_pages_category_sort", "category_code", "is_active", "sort_order", "id"),
        {"comment": "独立单页与条款协议内容（如注册协议 term、会员权益页等）"},
    )

    slug: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="全站唯一单页路径别名，如 term，创建后锁定不可改"
    )
    category_code: Mapped[str] = mapped_column(
        String(32), nullable=False, default="general", comment="单页分类编码：legal/membership/help/general"
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False, comment="单页标题")
    content_format: Mapped[str] = mapped_column(
        String(32), nullable=False, default="page_html_v1", comment="单页受限 HTML 格式版本"
    )
    content_html: Mapped[str] = mapped_column(
        Text, nullable=False, default="", comment="经服务端受限 HTML 净化后的单页正文"
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, comment="单页内容版本号，协议正文变更时自动递增"
    )
    sort_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="排序权重，值越小越靠前，NULL 表示未人工设置自动排最后"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="启用状态")
    remark: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="运营内部备注，不对外暴露")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="编辑乐观锁版本")


__all__ = ["ContentPage"]
