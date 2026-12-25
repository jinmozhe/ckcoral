"""阶段 5：新增历史迁移主键映射、旧媒体路径台账与非直购订单只读隔离表。

Revision ID: 20261225_05
Revises: 20261225_04
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261225_05"
down_revision = "20261225_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "legacy_id_mappings",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("entity_type", sa.String(length=40), nullable=False, comment="新业务实体类型"),
        sa.Column("legacy_table", sa.String(length=64), nullable=False, comment="旧站 MySQL 表名"),
        sa.Column("legacy_id", sa.String(length=64), nullable=False, comment="旧表主键字符串"),
        sa.Column("new_id", sa.Uuid(), nullable=False, comment="新表 UUID v7 主键"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.PrimaryKeyConstraint("id", name="pk_legacy_id_mappings"),
        sa.UniqueConstraint("legacy_table", "legacy_id", "entity_type", name="uq_legacy_id_mappings_key"),
        comment="旧站 MySQL 主键到新标准 PostgreSQL UUID v7 的幂等映射台账",
    )
    op.create_index("ix_legacy_id_mappings_entity_new", "legacy_id_mappings", ["entity_type", "new_id"], unique=False)

    op.create_table(
        "legacy_media_references",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("entity_type", sa.String(length=32), nullable=False, comment="归属新实体类型"),
        sa.Column("entity_id", sa.Uuid(), nullable=False, comment="归属新实体 UUID"),
        sa.Column("legacy_table", sa.String(length=64), nullable=False, comment="来源旧表"),
        sa.Column("legacy_id", sa.String(length=64), nullable=False, comment="来源旧表主键"),
        sa.Column("field_name", sa.String(length=48), nullable=False, comment="来源旧字段名"),
        sa.Column("legacy_path", sa.String(length=500), nullable=False, comment="清洗后的旧站相对路径"),
        sa.Column("target_scene", sa.String(length=32), nullable=False, comment="映射的新资产上传场景"),
        sa.Column("target_dir_hint", sa.String(length=120), nullable=False, comment="建议人工复制目标标准目录"),
        sa.Column("status", sa.String(length=24), nullable=False, comment="人工补录与关联状态"),
        sa.Column(
            "linked_asset_id",
            sa.Uuid(),
            nullable=True,
            comment="人工补录并导入标准资产表后关联的 asset_id",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.ForeignKeyConstraint(
            ["linked_asset_id"], ["assets.id"], name="fk_legacy_media_refs_asset", ondelete="SET NULL"
        ),
        sa.CheckConstraint(
            "status IN ('pending_manual_copy', 'linked', 'missing_source')",
            name="ck_legacy_media_refs_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_legacy_media_references"),
        sa.UniqueConstraint(
            "entity_type",
            "entity_id",
            "field_name",
            "legacy_path",
            name="uq_legacy_media_refs_unique",
        ),
        comment="旧站图片与视频相对路径台账，绝不向 assets 表伪造未复制文件",
    )
    op.create_index(
        "ix_legacy_media_refs_status_scene", "legacy_media_references", ["status", "target_scene", "id"], unique=False
    )

    op.create_table(
        "legacy_order_archives",
        sa.Column("id", sa.Uuid(), nullable=False, comment="UUID v7 业务主键"),
        sa.Column("legacy_order_id", sa.String(length=64), nullable=False, comment="旧 pin_order.id"),
        sa.Column("legacy_sn", sa.String(length=80), nullable=False, comment="旧订单号"),
        sa.Column("legacy_uid", sa.String(length=64), nullable=False, comment="旧用户 ID"),
        sa.Column("order_type", sa.String(length=32), nullable=False, comment="旧 order_type"),
        sa.Column("legacy_status", sa.String(length=32), nullable=False, comment="旧 status"),
        sa.Column("pay_type", sa.String(length=32), nullable=False, comment="旧 pay_type"),
        sa.Column("price_total", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("price_integral", sa.Integer(), nullable=False),
        sa.Column("price_rank", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("isolation_reason", sa.String(length=200), nullable=False, comment="隔离归档原因"),
        sa.Column(
            "summary_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="脱敏后的旧订单核心摘要",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, comment="创建时间（UTC）"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, comment="更新时间（UTC）"),
        sa.CheckConstraint("jsonb_typeof(summary_json) = 'object'", name="ck_legacy_order_archives_summary"),
        sa.PrimaryKeyConstraint("id", name="pk_legacy_order_archives"),
        sa.UniqueConstraint("legacy_order_id", name="uq_legacy_order_archives_legacy_id"),
        comment="旧站非直购、空类型或状态歧义订单的只读隔离归档表，不参与新系统升级与统计",
    )
    op.create_index(
        "ix_legacy_order_archives_type_status",
        "legacy_order_archives",
        ["order_type", "legacy_status", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_legacy_order_archives_type_status", table_name="legacy_order_archives")
    op.drop_table("legacy_order_archives")
    op.drop_index("ix_legacy_media_refs_status_scene", table_name="legacy_media_references")
    op.drop_table("legacy_media_references")
    op.drop_index("ix_legacy_id_mappings_entity_new", table_name="legacy_id_mappings")
    op.drop_table("legacy_id_mappings")
