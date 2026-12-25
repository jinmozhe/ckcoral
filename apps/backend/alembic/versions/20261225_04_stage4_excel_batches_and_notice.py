"""阶段 4：新增 Excel 导入批次与明细表及管理员新单提醒已读游标表。

Revision ID: 20261225_04
Revises: 20261225_03
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261225_04"
down_revision = "20261225_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "excel_import_batches",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("kind", sa.String(length=24), nullable=False, comment="批次类型：goods_import / orders_import"),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            comment="批次状态：previewed / committed / expired / failed",
        ),
        sa.Column("template_version", sa.String(length=32), nullable=False, comment="识别到的表格模板版本"),
        sa.Column("original_filename", sa.String(length=255), nullable=False, comment="上传的原始文件名"),
        sa.Column("file_sha256", sa.String(length=64), nullable=False, comment="上传文件 SHA-256 摘要"),
        sa.Column("total_rows", sa.Integer(), nullable=False, comment="解析的数据总行数"),
        sa.Column("valid_rows", sa.Integer(), nullable=False, comment="预检可执行行数"),
        sa.Column("invalid_rows", sa.Integer(), nullable=False, comment="预检校验不通过行数"),
        sa.Column("succeeded_rows", sa.Integer(), nullable=False, comment="提交成功行数"),
        sa.Column("skipped_rows", sa.Integer(), nullable=False, comment="提交跳过行数"),
        sa.Column("failed_rows", sa.Integer(), nullable=False, comment="提交失败行数"),
        sa.Column(
            "summary_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="批次扩展摘要（如批次号、告警信息）",
        ),
        sa.Column("operator_id", sa.Uuid(), nullable=True, comment="发起操作管理员 ID"),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True, comment="批次正式提交时间（UTC）"),
        sa.Column("revision", sa.Integer(), nullable=False, comment="乐观锁版本"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.ForeignKeyConstraint(
            ["operator_id"], ["admins.id"], name="fk_excel_import_batches_operator", ondelete="SET NULL"
        ),
        sa.CheckConstraint("kind IN ('goods_import', 'orders_import')", name="ck_excel_import_batches_kind"),
        sa.CheckConstraint(
            "status IN ('previewed', 'committed', 'expired', 'failed')", name="ck_excel_import_batches_status"
        ),
        sa.CheckConstraint(
            "total_rows >= 0 AND valid_rows >= 0 AND invalid_rows >= 0 "
            "AND succeeded_rows >= 0 AND skipped_rows >= 0 AND failed_rows >= 0",
            name="ck_excel_import_batches_counts",
        ),
        sa.CheckConstraint("jsonb_typeof(summary_json) = 'object'", name="ck_excel_import_batches_summary"),
        sa.CheckConstraint("revision > 0", name="ck_excel_import_batches_revision"),
        sa.PrimaryKeyConstraint("id", name="pk_excel_import_batches"),
        comment="商品导入与订单防错列回导两阶段批次审计台账",
    )
    op.create_index("ix_excel_import_batches_kind_id", "excel_import_batches", ["kind", "id"], unique=False)

    op.create_table(
        "excel_import_rows",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("batch_id", sa.Uuid(), nullable=False, comment="所属导入批次 ID"),
        sa.Column("row_number", sa.Integer(), nullable=False, comment="原始表格行号（表头为第 1 行）"),
        sa.Column("business_key", sa.String(length=120), nullable=False, comment="业务主键（货号或订单号）"),
        sa.Column("preview_status", sa.String(length=16), nullable=False, comment="预检结论：ready / skip / invalid"),
        sa.Column(
            "commit_status",
            sa.String(length=16),
            nullable=False,
            comment="提交结果：pending / succeeded / skipped / failed",
        ),
        sa.Column(
            "parsed_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="预检通过后的规范化数据载荷",
        ),
        sa.Column("preview_message", sa.String(length=300), nullable=False, comment="预检说明或拒绝原因"),
        sa.Column("commit_message", sa.String(length=300), nullable=False, comment="提交执行说明"),
        sa.Column("target_entity_id", sa.Uuid(), nullable=True, comment="关联商品 ID 或订单 ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["excel_import_batches.id"], name="fk_excel_import_rows_batch", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("batch_id", "row_number", name="uq_excel_import_rows_batch_num"),
        sa.CheckConstraint("row_number >= 2", name="ck_excel_import_rows_number"),
        sa.CheckConstraint("preview_status IN ('ready', 'skip', 'invalid')", name="ck_excel_import_rows_preview"),
        sa.CheckConstraint(
            "commit_status IN ('pending', 'succeeded', 'skipped', 'failed')", name="ck_excel_import_rows_commit"
        ),
        sa.CheckConstraint("jsonb_typeof(parsed_payload) = 'object'", name="ck_excel_import_rows_payload"),
        sa.PrimaryKeyConstraint("id", name="pk_excel_import_rows"),
        comment="Excel 两阶段导入逐行预检与提交结果明细",
    )
    op.create_index("ix_excel_import_rows_batch_num", "excel_import_rows", ["batch_id", "row_number"], unique=False)

    op.create_table(
        "admin_order_notice_cursors",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("admin_id", sa.Uuid(), nullable=False, comment="管理员 ID"),
        sa.Column(
            "last_read_at", sa.DateTime(timezone=True), nullable=False, comment="该管理员最近确认已读的 UTC 时间戳"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.ForeignKeyConstraint(
            ["admin_id"], ["admins.id"], name="fk_admin_order_notice_cursors_admin", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("admin_id", name="uq_admin_order_notice_cursors_admin"),
        sa.PrimaryKeyConstraint("id", name="pk_admin_order_notice_cursors"),
        comment="管理员个人直购新单提醒已读游标",
    )


def downgrade() -> None:
    op.drop_table("admin_order_notice_cursors")
    op.drop_index("ix_excel_import_rows_batch_num", table_name="excel_import_rows")
    op.drop_table("excel_import_rows")
    op.drop_index("ix_excel_import_batches_kind_id", table_name="excel_import_batches")
    op.drop_table("excel_import_batches")
