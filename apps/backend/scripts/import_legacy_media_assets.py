"""CK Coral 历史商品图片三层文件资产逐张标准化导入与核账 CLI。

功能与工程约束：
1. 默认只读 --dry-run 预检模式：核验源目录文件存在性、解码完整性与目标商品/订单映射，不写盘不写库。
2. 正式落库须显式同时传入 --apply 与 --confirm-database <目标库名> 防误写。
3. 严格逐张串行调用 AssetService.upload(scene=product, image_profile="product_gallery")：
   - 主文件 100% 保留原始高清原图字节与原尺寸（url）
   - 自动居中裁剪生成统一 1000x668 WebP 详情图（<= 200 KB，detail_url）
   - 自动居中裁剪生成统一 480x321 WebP 缩略图（<= 80 KB，thumb_url）
4. 单张提交短事务，同步写入 product_images（position=0）、更新 order_items.goods_image_url 为新 480px 缩略图 URL、
   回填 legacy_media_references（status='linked' 与 linked_asset_id），支持幂等断点续跑。
5. 提供 --verify-only 实盘与数据库全量核账模式。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse
from uuid import UUID

from PIL import Image, ImageOps
from sqlalchemy import CursorResult, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.request_metadata import RequestMetadata
from app.db.models.asset import Asset
from app.db.models.ckcoral_ops import LegacyMediaReference
from app.db.models.order import Order, OrderItem
from app.db.models.product import Product, ProductImage
from app.db.transaction import transaction_scope
from app.domains.assets.schemas import UploaderType, UploadScene
from app.services.assets import AssetService, AssetUploader
from app.services.storage import create_storage_provider

DEFAULT_TARGET_DIRS: tuple[str, ...] = (
    "20240316AF",
    "20250303",
    "20250305",
    "20250309",
    "20260210",
    "20260312",
    "20260416",
)


@dataclass(frozen=True, slots=True)
class ImportGroup:
    img_dir: str
    orig_path: str
    coral_path: str | None
    product_ids: tuple[UUID, ...]
    already_linked_count: int


def _extract_db_name(database_url: str) -> str:
    parsed = urlparse(database_url.replace("postgresql+asyncpg://", "postgresql://"))
    return parsed.path.lstrip("/")


async def _load_import_groups(session: AsyncSession, target_dirs: tuple[str, ...]) -> list[ImportGroup]:
    """按去重后的 original_img 路径聚合目标目录内的全部商品，保证共享原图只落盘一次。"""
    rows = (
        await session.execute(
            text(
                """
                SELECT
                    entity_id AS product_id,
                    SPLIT_PART(MAX(legacy_path) FILTER (WHERE field_name = 'original_img'), '/', 3) AS img_dir,
                    MAX(legacy_path) FILTER (WHERE field_name = 'original_img') AS orig_path,
                    MAX(legacy_path) FILTER (WHERE field_name = 'goods_img') AS coral_path,
                    MAX(status) FILTER (WHERE field_name = 'original_img') AS orig_status
                FROM legacy_media_references
                WHERE entity_type = 'product'
                  AND entity_id IN (
                      SELECT DISTINCT entity_id
                      FROM legacy_media_references
                      WHERE entity_type = 'product'
                        AND field_name = 'original_img'
                        AND SPLIT_PART(legacy_path, '/', 3) = ANY(:dirs)
                  )
                GROUP BY entity_id
                ORDER BY orig_path, entity_id
                """
            ),
            {"dirs": list(target_dirs)},
        )
    ).mappings()

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        orig_path = str(row["orig_path"] or "").strip()
        img_dir = str(row["img_dir"] or "").strip()
        if not orig_path or not img_dir:
            continue
        bucket = grouped.setdefault(
            orig_path,
            {
                "img_dir": img_dir,
                "coral_path": str(row["coral_path"]).strip() if row["coral_path"] else None,
                "product_ids": [],
                "already_linked_count": 0,
            },
        )
        bucket["product_ids"].append(row["product_id"])
        if row["orig_status"] == "linked":
            bucket["already_linked_count"] += 1

    return [
        ImportGroup(
            img_dir=item["img_dir"],
            orig_path=orig_path,
            coral_path=item["coral_path"],
            product_ids=tuple(item["product_ids"]),
            already_linked_count=int(item["already_linked_count"]),
        )
        for orig_path, item in sorted(grouped.items(), key=lambda kv: (kv[1]["img_dir"], kv[0]))
    ]


def _resolve_source_file(source_root: Path, group: ImportGroup) -> tuple[Path | None, str]:
    """优先取无水印原图 original_img，缺失时回退取 coral_ 展示图。"""
    orig_candidate = (source_root / Path(group.orig_path)).resolve()
    if orig_candidate.is_relative_to(source_root.resolve()) and orig_candidate.is_file():
        return orig_candidate, "original"
    if group.coral_path:
        coral_candidate = (source_root / Path(group.coral_path)).resolve()
        if coral_candidate.is_relative_to(source_root.resolve()) and coral_candidate.is_file():
            return coral_candidate, "fallback_coral"
    return None, "missing"


async def _run_dry_run(
    session: AsyncSession,
    *,
    source_root: Path,
    target_dirs: tuple[str, ...],
) -> dict[str, Any]:
    groups = await _load_import_groups(session, target_dirs)
    stats: Counter[str] = Counter()
    by_dir: dict[str, Counter[str]] = {}
    fallback_items: list[dict[str, str]] = []
    missing_items: list[dict[str, str]] = []
    decode_errors: list[dict[str, str]] = []
    total_source_bytes = 0

    for group in groups:
        dstat = by_dir.setdefault(group.img_dir, Counter())
        dstat["groups"] += 1
        dstat["products"] += len(group.product_ids)
        stats["total_groups"] += 1
        stats["total_products"] += len(group.product_ids)
        if group.already_linked_count == len(group.product_ids):
            stats["already_linked_groups"] += 1

        chosen, kind = _resolve_source_file(source_root, group)
        if chosen is None:
            stats["missing_source"] += 1
            dstat["missing_source"] += 1
            missing_items.append({"dir": group.img_dir, "orig_path": group.orig_path})
            continue
        if kind == "fallback_coral":
            stats["fallback_coral"] += 1
            dstat["fallback_coral"] += 1
            fallback_items.append({"dir": group.img_dir, "orig_path": group.orig_path, "used": str(chosen.name)})
        else:
            stats["original_ok"] += 1
            dstat["original_ok"] += 1

        total_source_bytes += chosen.stat().st_size
        try:
            with Image.open(chosen) as opened:
                opened.verify()
            with Image.open(chosen) as opened:
                im = ImageOps.exif_transpose(opened)
                _ = im.size
        except Exception as exc:
            stats["decode_errors"] += 1
            decode_errors.append({"file": str(chosen), "error": str(exc)})

    return {
        "mode": "dry_run",
        "source_root": str(source_root),
        "target_dirs": list(target_dirs),
        "summary": {
            **dict(stats),
            "total_source_mb": round(total_source_bytes / (1024 * 1024), 2),
        },
        "by_dir": {k: dict(v) for k, v in sorted(by_dir.items())},
        "fallback_coral_samples": fallback_items[:20],
        "missing_source_samples": missing_items[:20],
        "decode_errors": decode_errors[:20],
    }


async def _run_apply(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    source_root: Path,
    target_dirs: tuple[str, ...],
) -> dict[str, Any]:
    settings = get_settings()
    storage = create_storage_provider(settings)
    metadata = RequestMetadata(
        request_id="legacy-media-import",
        trace_id="legacy-media-import",
        ip_address="127.0.0.1",
        user_agent_summary="import_legacy_media_assets/1.0",
        release_version=settings.release_version,
    )
    uploader = AssetUploader(type=UploaderType.SYSTEM, id=None)

    async with session_factory() as init_session:
        groups = await _load_import_groups(init_session, target_dirs)

    total_groups = len(groups)
    stats: Counter[str] = Counter()
    fallback_records: list[dict[str, str]] = []
    missing_records: list[dict[str, str]] = []
    failed_records: list[dict[str, str]] = []
    started_at = time.monotonic()

    print(
        f"开始逐张导入 {total_groups} 张去重原图（覆盖 {sum(len(g.product_ids) for g in groups)} 件商品）...",
        flush=True,
    )

    for idx, group in enumerate(groups, start=1):
        chosen, kind = _resolve_source_file(source_root, group)
        if chosen is None:
            stats["missing_source"] += 1
            missing_records.append({"dir": group.img_dir, "orig_path": group.orig_path})
            async with session_factory() as session, transaction_scope(session):
                await session.execute(
                    update(LegacyMediaReference)
                    .where(
                        LegacyMediaReference.entity_type == "product",
                        LegacyMediaReference.entity_id.in_(group.product_ids),
                        LegacyMediaReference.field_name.in_(("original_img", "goods_img", "goods_thumb")),
                        LegacyMediaReference.status == "pending_manual_copy",
                    )
                    .values(status="missing_source")
                )
            continue

        if kind == "fallback_coral":
            stats["fallback_coral"] += 1
            fallback_records.append({"dir": group.img_dir, "orig_path": group.orig_path, "used": chosen.name})

        try:
            async with session_factory() as session:
                asset_service = AssetService(
                    session=session,
                    session_factory=session_factory,
                    settings=settings,
                    storage=storage,
                    metadata=metadata,
                )
                with chosen.open("rb") as stream:
                    asset_read = await asset_service.upload(
                        source=stream,
                        original_name=f"{group.img_dir}_{chosen.name}",
                        scene=UploadScene.PRODUCT,
                        uploader=uploader,
                        image_profile="product_gallery",
                    )

                thumb_for_order = asset_read.thumb_url or asset_read.url
                async with transaction_scope(session):
                    existing_imgs = list(
                        (
                            await session.scalars(
                                select(ProductImage).where(
                                    ProductImage.product_id.in_(group.product_ids),
                                    ProductImage.position == 0,
                                )
                            )
                        ).all()
                    )
                    existing_by_pid = {img.product_id: img for img in existing_imgs}
                    for pid in group.product_ids:
                        existing = existing_by_pid.get(pid)
                        if existing is None:
                            session.add(ProductImage(product_id=pid, asset_id=asset_read.id, position=0))
                            stats["product_images_inserted"] += 1
                        elif existing.asset_id != asset_read.id:
                            existing.asset_id = asset_read.id
                            stats["product_images_updated"] += 1
                        else:
                            stats["product_images_unchanged"] += 1

                    order_item_result = cast(
                        CursorResult[Any],
                        await session.execute(
                            update(OrderItem)
                            .where(OrderItem.product_id.in_(group.product_ids))
                            .values(goods_image_url=thumb_for_order)
                        ),
                    )
                    stats["order_items_updated"] += int(order_item_result.rowcount or 0)

                    ref_result = cast(
                        CursorResult[Any],
                        await session.execute(
                            update(LegacyMediaReference)
                            .where(
                                LegacyMediaReference.entity_type == "product",
                                LegacyMediaReference.entity_id.in_(group.product_ids),
                                LegacyMediaReference.field_name.in_(("original_img", "goods_img", "goods_thumb")),
                            )
                            .values(status="linked", linked_asset_id=asset_read.id)
                        ),
                    )
                    stats["legacy_refs_linked"] += int(ref_result.rowcount or 0)

            stats["groups_succeeded"] += 1
            stats["products_bound"] += len(group.product_ids)
            stats["total_orig_bytes"] += int(asset_read.file_size)
            stats["total_detail_bytes"] += int(asset_read.detail_size or 0)
            stats["total_thumb_bytes"] += int(asset_read.thumb_size or 0)
        except Exception as exc:
            stats["groups_failed"] += 1
            failed_records.append({"dir": group.img_dir, "orig_path": group.orig_path, "error": str(exc)})
            print(f"[ERROR] [{idx}/{total_groups}] {group.orig_path}: {exc}", file=sys.stderr, flush=True)

        if idx % 100 == 0 or idx == total_groups:
            elapsed = time.monotonic() - started_at
            print(
                f"进度 [{idx}/{total_groups}] 成功={stats['groups_succeeded']} 失败={stats['groups_failed']} "
                f"商品绑定={stats['products_bound']} 订单项更新={stats['order_items_updated']} 耗时={elapsed:.1f}s",
                flush=True,
            )

    async with session_factory() as verify_session:
        verification = await _run_verify(verify_session, target_dirs=target_dirs)

    return {
        "mode": "apply",
        "elapsed_seconds": round(time.monotonic() - started_at, 2),
        "import_stats": {
            **dict(stats),
            "total_orig_mb": round(stats["total_orig_bytes"] / (1024 * 1024), 2),
            "total_detail_mb": round(stats["total_detail_bytes"] / (1024 * 1024), 2),
            "total_thumb_mb": round(stats["total_thumb_bytes"] / (1024 * 1024), 2),
        },
        "fallback_coral_records": fallback_records,
        "missing_source_records": missing_records,
        "failed_records": failed_records,
        "verification": verification,
    }


async def _run_verify(session: AsyncSession, *, target_dirs: tuple[str, ...]) -> dict[str, Any]:
    settings = get_settings()
    upload_root = settings.upload_local_root.resolve()

    # 1. 目标 7 目录商品与绑定率核对
    groups = await _load_import_groups(session, target_dirs)
    target_product_ids = [pid for g in groups for pid in g.product_ids]
    total_target_products = len(target_product_ids)

    bound_product_count = int(
        (
            await session.scalar(
                select(func.count(func.distinct(ProductImage.product_id))).where(
                    ProductImage.product_id.in_(target_product_ids)
                )
            )
        )
        or 0
    )

    # 2. 全站在售商品与全部待交易订单图片覆盖率核对
    on_sale_total = int((await session.scalar(select(func.count(Product.id)).where(Product.status == "on_sale"))) or 0)
    on_sale_with_img = int(
        (
            await session.scalar(
                select(func.count(func.distinct(Product.id)))
                .join(ProductImage, ProductImage.product_id == Product.id)
                .where(Product.status == "on_sale")
            )
        )
        or 0
    )

    pending_orders_total = int(
        (await session.scalar(select(func.count(func.distinct(Order.id))).where(Order.status == "pending_meetup"))) or 0
    )
    pending_orders_with_img = int(
        (
            await session.scalar(
                select(func.count(func.distinct(Order.id)))
                .join(OrderItem, OrderItem.order_id == Order.id)
                .where(
                    Order.status == "pending_meetup",
                    OrderItem.goods_image_url.like("/static/uploads/%"),
                )
            )
        )
        or 0
    )

    # 3. 2026 年订单覆盖率与旧路径残留核对
    orders_2026_with_img = int(
        (
            await session.scalar(
                text(
                    """
                    SELECT COUNT(DISTINCT o.id)
                    FROM orders o
                    JOIN order_items oi ON oi.order_id = o.id
                    WHERE o.created_at >= '2026-01-01 00:00:00+08'
                      AND oi.goods_image_url LIKE '/static/uploads/%'
                    """
                )
            )
        )
        or 0
    )
    legacy_path_in_order_items = int(
        (
            await session.scalar(
                select(func.count(OrderItem.id)).where(
                    OrderItem.goods_image_url.is_not(None),
                    ~OrderItem.goods_image_url.like("/static/uploads/%"),
                )
            )
        )
        or 0
    )

    # 4. 全部系统导入资产的磁盘 3 文件真实存在与大小一致性核验
    system_assets = list(
        (
            await session.scalars(
                select(Asset).where(
                    Asset.uploader_type == UploaderType.SYSTEM.value,
                    Asset.scene == UploadScene.PRODUCT.value,
                )
            )
        ).all()
    )
    missing_disk_files = 0
    size_mismatch_files = 0
    missing_detail_variant = 0
    missing_thumb_variant = 0
    detail_over_200kb = 0
    thumb_over_80kb = 0

    for asset in system_assets:
        orig_disk = upload_root / asset.file_key
        if not orig_disk.is_file():
            missing_disk_files += 1
        elif orig_disk.stat().st_size != asset.file_size:
            size_mismatch_files += 1

        if not asset.detail_file_key or not asset.detail_url or not asset.detail_size:
            missing_detail_variant += 1
        else:
            detail_disk = upload_root / asset.detail_file_key
            if not detail_disk.is_file():
                missing_disk_files += 1
            elif detail_disk.stat().st_size != asset.detail_size:
                size_mismatch_files += 1
            if asset.detail_size > 200 * 1024:
                detail_over_200kb += 1

        if not asset.thumb_file_key or not asset.thumb_url or not asset.thumb_size:
            missing_thumb_variant += 1
        else:
            thumb_disk = upload_root / asset.thumb_file_key
            if not thumb_disk.is_file():
                missing_disk_files += 1
            elif thumb_disk.stat().st_size != asset.thumb_size:
                size_mismatch_files += 1
            if asset.thumb_size > 80 * 1024:
                thumb_over_80kb += 1

    all_passed = (
        bound_product_count == total_target_products
        and on_sale_with_img == on_sale_total
        and pending_orders_with_img == pending_orders_total
        and legacy_path_in_order_items == 0
        and missing_disk_files == 0
        and size_mismatch_files == 0
        and missing_detail_variant == 0
        and missing_thumb_variant == 0
        and detail_over_200kb == 0
        and thumb_over_80kb == 0
    )

    return {
        "all_passed": all_passed,
        "target_products_total": total_target_products,
        "target_products_bound": bound_product_count,
        "on_sale_products_total": on_sale_total,
        "on_sale_products_with_image": on_sale_with_img,
        "pending_orders_total": pending_orders_total,
        "pending_orders_with_image": pending_orders_with_img,
        "orders_2026_with_image": orders_2026_with_img,
        "legacy_path_in_order_items": legacy_path_in_order_items,
        "system_product_assets_count": len(system_assets),
        "missing_disk_files": missing_disk_files,
        "size_mismatch_files": size_mismatch_files,
        "missing_detail_variant": missing_detail_variant,
        "missing_thumb_variant": missing_thumb_variant,
        "detail_over_200kb": detail_over_200kb,
        "thumb_over_80kb": thumb_over_80kb,
    }


async def _run_cli(args: argparse.Namespace) -> int:
    settings = get_settings()
    database_url = settings.database_url
    if not database_url:
        print("ERROR: DATABASE_URL 未配置", file=sys.stderr)
        return 2
    target_dirs = tuple(d.strip() for d in args.dirs.split(",") if d.strip()) if args.dirs else DEFAULT_TARGET_DIRS
    source_root = Path(args.source_root).resolve()

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        if args.verify_only:
            async with session_factory() as session:
                report = await _run_verify(session, target_dirs=target_dirs)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["all_passed"] else 1

        if not source_root.is_dir():
            print(f"ERROR: 源图片根目录不存在: {source_root}", file=sys.stderr)
            return 2

        if not args.apply:
            async with session_factory() as session:
                report = await _run_dry_run(session, source_root=source_root, target_dirs=target_dirs)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        actual_db = _extract_db_name(database_url)
        if not args.confirm_database or args.confirm_database != actual_db:
            print(
                f"ERROR: --apply 必须配合 --confirm-database {actual_db} 防误操作",
                file=sys.stderr,
            )
            return 2

        result = await _run_apply(session_factory, source_root=source_root, target_dirs=target_dirs)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["verification"]["all_passed"] else 1
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="CK Coral 历史商品图片三层文件资产逐张标准化导入与核账 CLI")
    parser.add_argument(
        "--source-root",
        default=str(Path(__file__).resolve().parents[3] / "temp" / "legacy_uploads"),
        help="包含 Uploads/images/... 的本地暂存源目录（默认 temp/legacy_uploads）",
    )
    parser.add_argument(
        "--dirs",
        default="",
        help="逗号分隔的目标日期目录（默认 20240316AF,20250303,20250305,20250309,20260210,20260312,20260416）",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="显式执行真实文件资产上传与数据库更新（默认只读 dry-run 预检）",
    )
    parser.add_argument(
        "--confirm-database",
        default="",
        help="与 --apply 配合使用，必须精确匹配 DATABASE_URL 中的目标库名",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="仅执行磁盘文件与数据库绑定完整性核账",
    )
    raise SystemExit(asyncio.run(_run_cli(parser.parse_args())))


if __name__ == "__main__":
    main()
