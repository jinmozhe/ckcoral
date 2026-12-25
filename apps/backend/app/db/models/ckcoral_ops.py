"""CK Coral 阶段 3-4 扩展标准数据模型：积分规则、公开反馈、Excel 批次审计与新单已读游标。"""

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


class ExcelImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "excel_import_batches"
    __table_args__ = (
        CheckConstraint("kind IN ('goods_import', 'orders_import')", name="ck_excel_import_batches_kind"),
        CheckConstraint(
            "status IN ('previewed', 'committed', 'expired', 'failed')", name="ck_excel_import_batches_status"
        ),
        CheckConstraint(
            "total_rows >= 0 AND valid_rows >= 0 AND invalid_rows >= 0 "
            "AND succeeded_rows >= 0 AND skipped_rows >= 0 AND failed_rows >= 0",
            name="ck_excel_import_batches_counts",
        ),
        CheckConstraint("jsonb_typeof(summary_json) = 'object'", name="ck_excel_import_batches_summary"),
        CheckConstraint("revision > 0", name="ck_excel_import_batches_revision"),
        Index("ix_excel_import_batches_kind_id", "kind", "id"),
        {"comment": "商品导入与订单防错列回导两阶段批次审计台账"},
    )

    kind: Mapped[str] = mapped_column(String(24), nullable=False, comment="批次类型：goods_import / orders_import")
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="previewed", comment="批次状态：previewed / committed / expired / failed"
    )
    template_version: Mapped[str] = mapped_column(String(32), nullable=False, comment="识别到的表格模板版本")
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False, comment="上传的原始文件名")
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, comment="上传文件 SHA-256 摘要")
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="解析的数据总行数")
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="预检可执行行数")
    invalid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="预检校验不通过行数")
    succeeded_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="提交成功行数")
    skipped_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="提交跳过行数")
    failed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="提交失败行数")
    summary_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, comment="批次扩展摘要（如批次号、告警信息）"
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admins.id", ondelete="SET NULL"), nullable=True, default=None, comment="发起操作管理员 ID"
    )
    committed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, comment="批次正式提交时间（UTC）"
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="乐观锁版本")


class ExcelImportRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "excel_import_rows"
    __table_args__ = (
        UniqueConstraint("batch_id", "row_number", name="uq_excel_import_rows_batch_num"),
        CheckConstraint("row_number >= 2", name="ck_excel_import_rows_number"),
        CheckConstraint("preview_status IN ('ready', 'skip', 'invalid')", name="ck_excel_import_rows_preview"),
        CheckConstraint(
            "commit_status IN ('pending', 'succeeded', 'skipped', 'failed')", name="ck_excel_import_rows_commit"
        ),
        CheckConstraint("jsonb_typeof(parsed_payload) = 'object'", name="ck_excel_import_rows_payload"),
        Index("ix_excel_import_rows_batch_num", "batch_id", "row_number"),
        {"comment": "Excel 两阶段导入逐行预检与提交结果明细"},
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("excel_import_batches.id", ondelete="CASCADE"), nullable=False, comment="所属导入批次 ID"
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False, comment="原始表格行号（表头为第 1 行）")
    business_key: Mapped[str] = mapped_column(
        String(120), nullable=False, default="", comment="业务主键（货号或订单号）"
    )
    preview_status: Mapped[str] = mapped_column(String(16), nullable=False, comment="预检结论：ready / skip / invalid")
    commit_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", comment="提交结果：pending / succeeded / skipped / failed"
    )
    parsed_payload: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, comment="预检通过后的规范化数据载荷"
    )
    preview_message: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="预检说明或拒绝原因")
    commit_message: Mapped[str] = mapped_column(String(300), nullable=False, default="", comment="提交执行说明")
    target_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True, default=None, comment="关联商品 ID 或订单 ID"
    )


class AdminOrderNoticeCursor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "admin_order_notice_cursors"
    __table_args__ = (
        UniqueConstraint("admin_id", name="uq_admin_order_notice_cursors_admin"),
        {"comment": "管理员个人直购新单提醒已读游标"},
    )

    admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("admins.id", ondelete="CASCADE"), nullable=False, comment="管理员 ID"
    )
    last_read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="该管理员最近确认已读的 UTC 时间戳"
    )


__all__ = [
    "AdminOrderNoticeCursor",
    "CustomerFeedback",
    "ExcelImportBatch",
    "ExcelImportRow",
    "PointsRule",
]
