"""CK Coral 阶段 4 应用服务：Excel 商品两阶段导入、订单防错列导出回导、新单提醒与直购销量看板。"""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal, TypeVar, cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.core.xlsx_codec import XlsxFormatError, build_xlsx_bytes, parse_xlsx_rows
from app.db.models.asset import Asset
from app.db.models.ckcoral_ops import AdminOrderNoticeCursor, ExcelImportBatch, ExcelImportRow
from app.db.models.identity import User
from app.db.models.inventory import InventoryAccount
from app.db.models.order import Order, OrderItem
from app.db.models.product import Category, Product, ProductImage, ProductSku
from app.db.transaction import transaction_scope
from app.domains.admin.permissions import PermissionCode
from app.domains.assets.schemas import UploadScene
from app.services.admin_audit import AdminAuditCoordinator
from app.services.direct_commerce import DirectCommerceService
from app.services.direct_commerce_schemas import DirectOrderStatus
from app.services.direct_excel_schemas import (
    DirectOrderMarkReadOut,
    DirectOrderNoticeCountRead,
    DirectSalesBucketRead,
    DirectSalesDashboardRead,
    ExcelBatchCommitOut,
    ExcelBatchHistoryRead,
    ExcelBatchKind,
    ExcelBatchStatus,
    ExcelCommitRowRead,
    ExcelCommitRowStatus,
    ExcelPreviewRowStatus,
    GoodsExcelPreviewRead,
    GoodsExcelPreviewRowRead,
    OrderExcelPreviewRead,
    OrderExcelPreviewRowRead,
    SalesGranularity,
)

T = TypeVar("T")
_CENT = Decimal("0.01")
_MARKET_MULTIPLIER = Decimal("1.2")
_MAX_EXPORT_ROWS = 10_000

_GOODS_HEADER_ALIASES: dict[str, set[str]] = {
    "category": {"分类", "商品分类", "所属分类", "category", "category_name", "cate"},
    "sn": {"货号", "商品货号", "编号", "sku", "sn", "goods_sn"},
    "name": {"名称", "商品名称", "标题", "品名", "name", "title", "goods_name"},
    "price": {"售价", "价格", "港币售价", "单价", "price", "shop_price", "hkd"},
    "images": {"图片", "主图", "相册", "图集", "图片资产", "images", "gallery", "img"},
    "video": {"视频", "视频资产", "video", "video_asset"},
    "description": {"简介", "描述", "商品简介", "备注", "description", "intro"},
    "batch_code": {"批次", "批次号", "备货批次", "batch", "batch_code"},
}

_ORDER_HEADER_ALIASES: dict[str, set[str]] = {
    "order_no": {"订单号", "订单编号", "单号", "order_no", "order_sn"},
    "status": {"订单状态", "状态", "目标状态", "status", "order_status"},
    "member_level": {"会员等级", "等级", "rank", "member_level", "level"},
    "admin_remark": {"运营备注", "备注", "客服备注", "admin_remark", "remark"},
}

_STATUS_TEXT_MAP: dict[str, Literal["pending_meetup", "completed", "cancelled"]] = {
    "已完成": "completed",
    "成交": "completed",
    "已成交": "completed",
    "completed": "completed",
    "done": "completed",
    "已取消": "cancelled",
    "取消": "cancelled",
    "已作废": "cancelled",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "待交易": "pending_meetup",
    "待交收": "pending_meetup",
    "待当面交收": "pending_meetup",
    "pending_meetup": "pending_meetup",
    "pending": "pending_meetup",
}

_STATUS_LABEL_CN: dict[str, str] = {
    "pending_meetup": "待交易",
    "completed": "已完成",
    "cancelled": "已取消",
}


def _normalize_header(raw: str) -> str:
    return raw.strip().lower().replace("（", "(").replace("）", ")").replace(" ", "")


def _resolve_header_map(header_row: list[str], aliases: dict[str, set[str]]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(header_row):
        norm = _normalize_header(cell)
        if not norm:
            continue
        for field_key, names in aliases.items():
            if field_key in mapping:
                continue
            if norm in names:
                mapping[field_key] = idx
                break
    return mapping


def _cell(row: list[str], idx: int | None) -> str:
    if idx is None or idx >= len(row):
        return ""
    return row[idx]


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _try_parse_uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


class DirectExcelOpsService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        audit: AdminAuditCoordinator | None = None,
        actor_id: UUID | None = None,
    ) -> None:
        self.session = session
        self.audit = audit
        self.actor_id = actor_id

    async def _admin_write(
        self,
        action: str,
        permission: PermissionCode,
        target_type: str,
        target_id: UUID | None,
        changed_fields: dict[str, object],
        operation: Callable[[], Awaitable[T]],
    ) -> T:
        if self.audit is None or self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        return await self.audit.execute(
            action=action,
            permission=permission,
            target_type=target_type,
            target_id=target_id,
            changed_fields=changed_fields,
            operation=operation,
        )

    async def _resolve_asset_by_token(self, token: str, *, expected_scene: UploadScene) -> Asset | None:
        cleaned = token.strip()
        if not cleaned:
            return None
        parsed_id = _try_parse_uuid(cleaned)
        if parsed_id is not None:
            asset = (await self.session.scalars(select(Asset).where(Asset.id == parsed_id))).one_or_none()
        else:
            asset = (
                await self.session.scalars(
                    select(Asset).where(or_(Asset.url == cleaned, Asset.file_key == cleaned)).limit(1)
                )
            ).one_or_none()
        if asset is None or asset.scene != expected_scene.value:
            return None
        return asset

    async def preview_goods_import(
        self,
        *,
        filename: str,
        file_bytes: bytes,
        default_batch_code: str | None = None,
    ) -> GoodsExcelPreviewRead:
        try:
            raw_rows = parse_xlsx_rows(file_bytes)
        except XlsxFormatError as exc:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message=str(exc)) from exc

        if len(raw_rows) < 2:
            raise AppException(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message="表格至少需要包含 1 行表头和 1 行商品数据",
            )

        headers = raw_rows[0]
        col_map = _resolve_header_map(headers, _GOODS_HEADER_ALIASES)
        missing_required = [key for key in ("category", "sn", "name", "price") if key not in col_map]
        if missing_required:
            labels = {"category": "商品分类", "sn": "货号", "name": "商品名称", "price": "售价"}
            missing_text = "、".join(labels[key] for key in missing_required)
            raise AppException(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message=f"商品表格缺少必填列：{missing_text}",
            )

        clean_batch_code = default_batch_code.strip() if default_batch_code and default_batch_code.strip() else None
        file_sha = hashlib.sha256(file_bytes).hexdigest()

        categories = list((await self.session.scalars(select(Category).where(Category.is_active.is_(True)))).all())
        cat_by_name = {cat.name.strip().lower(): cat for cat in categories}
        cat_by_slug = {cat.slug.strip().lower(): cat for cat in categories if cat.slug}

        existing_sns = {
            sn.strip().lower()
            for sn in (
                await self.session.scalars(
                    select(Product.sn).where(
                        Product.sale_mode == "direct_meetup",
                        Product.sn.is_not(None),
                        Product.is_batch_sealed.is_(False),
                        Product.is_sold_out.is_(False),
                    )
                )
            ).all()
            if sn
        }
        existing_sku_codes = {
            code.strip().lower() for code in (await self.session.scalars(select(ProductSku.code))).all() if code
        }

        seen_in_file: set[str] = set()
        preview_rows: list[GoodsExcelPreviewRowRead] = []
        db_rows: list[ExcelImportRow] = []
        warnings: list[str] = []
        valid_count = 0
        invalid_count = 0
        batch_id = new_uuid7()

        for offset, row in enumerate(raw_rows[1:], start=2):
            if all(not cell.strip() for cell in row):
                continue
            cat_raw = _cell(row, col_map.get("category")).strip()
            sn_raw = _cell(row, col_map.get("sn")).strip()
            # 纠正旧站误删所有空格的缺陷：仅修剪首尾空白，保留名称中间空格。
            name_raw = _cell(row, col_map.get("name")).strip()
            price_raw = _cell(row, col_map.get("price")).strip().replace(",", "")
            images_raw = _cell(row, col_map.get("images")).strip()
            video_raw = _cell(row, col_map.get("video")).strip()
            desc_raw = _cell(row, col_map.get("description")).strip()
            row_batch = _cell(row, col_map.get("batch_code")).strip() or clean_batch_code

            errors: list[str] = []
            matched_cat = cat_by_name.get(cat_raw.lower()) or cat_by_slug.get(cat_raw.lower())
            if not cat_raw or matched_cat is None:
                errors.append(f"未找到启用的商品分类「{cat_raw or '空'}」")

            if not sn_raw or len(sn_raw) > 64:
                errors.append("货号不能为空且不超过 64 字符")
            else:
                sn_key = sn_raw.lower()
                if sn_key in seen_in_file:
                    errors.append(f"表格内存在重复货号「{sn_raw}」")
                elif sn_key in existing_sns or sn_key in existing_sku_codes:
                    errors.append(f"货号「{sn_raw}」与现存活跃直购商品或 SKU 编码冲突")
                seen_in_file.add(sn_key)

            if not name_raw or len(name_raw) > 200:
                errors.append("商品名称不能为空且不超过 200 字符")

            parsed_price: Decimal | None = None
            market_price: Decimal | None = None
            try:
                candidate_price = Decimal(price_raw)
                if candidate_price <= Decimal("0") or not candidate_price.is_finite():
                    errors.append("售价必须大于 0")
                else:
                    parsed_price = _quantize_money(candidate_price)
                    market_price = _quantize_money(parsed_price * _MARKET_MULTIPLIER)
            except InvalidOperation, ValueError:
                errors.append(f"售价格式无效「{price_raw}」")

            # 纠正旧站 explode('|', '') 写空相册缺陷：过滤全部空白项。
            image_tokens = [part.strip() for part in images_raw.split("|") if part.strip()] if images_raw else []
            resolved_image_ids: list[str] = []
            for token in image_tokens:
                asset = await self._resolve_asset_by_token(token, expected_scene=UploadScene.PRODUCT)
                if asset is None:
                    warnings.append(f"第 {offset} 行图片标识「{token}」未匹配到已上传的商品图片资产，导入后可人工补传")
                else:
                    resolved_image_ids.append(str(asset.id))

            video_asset_id: str | None = None
            if video_raw:
                video_asset = await self._resolve_asset_by_token(video_raw, expected_scene=UploadScene.PRODUCT_VIDEO)
                if video_asset is None:
                    warnings.append(f"第 {offset} 行视频标识「{video_raw}」未匹配到商品视频资产，已忽略")
                else:
                    video_asset_id = str(video_asset.id)

            preview_status: ExcelPreviewRowStatus = "invalid" if errors else "ready"
            if preview_status == "ready":
                valid_count += 1
                msg = "校验通过，将创建未封存下架直购商品（可用库存 1）"
            else:
                invalid_count += 1
                msg = "；".join(errors)

            parsed_payload: dict[str, object] = (
                {
                    "category_id": str(matched_cat.id),
                    "category_name": matched_cat.name,
                    "sn": sn_raw,
                    "name": name_raw,
                    "price": str(parsed_price),
                    "market_price": str(market_price),
                    "batch_code": row_batch,
                    "description": desc_raw,
                    "image_asset_ids": resolved_image_ids,
                    "video_asset_id": video_asset_id,
                }
                if preview_status == "ready" and matched_cat is not None and parsed_price is not None
                else {}
            )

            preview_rows.append(
                GoodsExcelPreviewRowRead(
                    row_number=offset,
                    sn=sn_raw,
                    name=name_raw,
                    category_name=matched_cat.name if matched_cat else cat_raw,
                    category_id=matched_cat.id if matched_cat else None,
                    price=parsed_price,
                    market_price=market_price,
                    batch_code=row_batch,
                    image_count=len(resolved_image_ids),
                    has_video=video_asset_id is not None,
                    preview_status=preview_status,
                    message=msg,
                )
            )
            db_rows.append(
                ExcelImportRow(
                    id=new_uuid7(),
                    batch_id=batch_id,
                    row_number=offset,
                    business_key=sn_raw[:120],
                    preview_status=preview_status,
                    commit_status="pending",
                    parsed_payload=parsed_payload,
                    preview_message=msg[:300],
                    commit_message="",
                )
            )

        batch = ExcelImportBatch(
            id=batch_id,
            kind="goods_import",
            status="previewed",
            template_version="goods_v1",
            original_filename=filename[:255] or "goods.xlsx",
            file_sha256=file_sha,
            total_rows=len(db_rows),
            valid_rows=valid_count,
            invalid_rows=invalid_count,
            succeeded_rows=0,
            skipped_rows=0,
            failed_rows=0,
            summary_json={"batch_code": clean_batch_code, "warnings": warnings[:50]},
            operator_id=self.actor_id,
            revision=1,
        )
        async with transaction_scope(self.session):
            self.session.add(batch)
            await self.session.flush()
            self.session.add_all(db_rows)
            await self.session.flush()

        return GoodsExcelPreviewRead(
            batch_id=batch_id,
            template_version="goods_v1",
            original_filename=batch.original_filename,
            batch_code=clean_batch_code,
            total_rows=len(preview_rows),
            valid_rows=valid_count,
            invalid_rows=invalid_count,
            warnings=warnings[:50],
            rows=preview_rows,
        )

    async def commit_goods_import(self, batch_id: UUID) -> ExcelBatchCommitOut:
        async def operation() -> ExcelBatchCommitOut:
            batch = (
                await self.session.scalars(
                    select(ExcelImportBatch)
                    .where(ExcelImportBatch.id == batch_id, ExcelImportBatch.kind == "goods_import")
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if batch is None:
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="商品导入预检批次不存在")
            if batch.status != "previewed":
                raise AppException(
                    status_code=409,
                    code=ErrorCode.STATE_CONFLICT,
                    message=f"该批次当前状态为 {batch.status}，不可重复提交",
                )

            rows = list(
                (
                    await self.session.scalars(
                        select(ExcelImportRow)
                        .where(ExcelImportRow.batch_id == batch.id)
                        .order_by(ExcelImportRow.row_number.asc())
                        .with_for_update()
                    )
                ).all()
            )
            succeeded = 0
            skipped = 0
            failed = 0
            out_rows: list[ExcelCommitRowRead] = []

            for row in rows:
                if row.preview_status != "ready":
                    row.commit_status = "skipped"
                    row.commit_message = row.preview_message or "预检未通过，已跳过"
                    skipped += 1
                    out_rows.append(
                        ExcelCommitRowRead(
                            row_number=row.row_number,
                            business_key=row.business_key,
                            commit_status="skipped",
                            target_entity_id=None,
                            message=row.commit_message,
                        )
                    )
                    continue

                payload = row.parsed_payload
                sn = str(payload.get("sn", "")).strip()
                name = str(payload.get("name", "")).strip()
                category_id = UUID(str(payload["category_id"]))
                price = Decimal(str(payload["price"]))
                market_price = Decimal(str(payload["market_price"]))
                batch_code = cast(str | None, payload.get("batch_code"))
                description = str(payload.get("description", ""))
                image_ids = [UUID(str(item)) for item in cast(list[object], payload.get("image_asset_ids", []))]
                video_raw_id = cast(str | None, payload.get("video_asset_id"))
                video_id = UUID(video_raw_id) if video_raw_id else None

                conflict = await self.session.scalar(select(ProductSku.id).where(ProductSku.code == sn).limit(1))
                if conflict is not None:
                    row.commit_status = "failed"
                    row.commit_message = f"提交时货号/SKU 编码「{sn}」已存在，避免重复建品"
                    failed += 1
                    out_rows.append(
                        ExcelCommitRowRead(
                            row_number=row.row_number,
                            business_key=sn,
                            commit_status="failed",
                            target_entity_id=None,
                            message=row.commit_message,
                        )
                    )
                    continue

                product_id = new_uuid7()
                sku_id = new_uuid7()
                product = Product(
                    id=product_id,
                    sn=sn,
                    name=name,
                    description=description,
                    description_version=1,
                    product_type="physical",
                    sale_mode="direct_meetup",
                    category_id=category_id,
                    video_asset_id=video_id,
                    purchase_limit_quantity=0,
                    status="off_sale",
                    is_batch_sealed=False,
                    batch_code=batch_code,
                    is_sold_out=False,
                    is_home_recommended=False,
                    home_recommend_sort=None,
                    revision=1,
                )
                sku = ProductSku(
                    id=sku_id,
                    product_id=product_id,
                    code=sn,
                    image_asset_id=image_ids[0] if image_ids else None,
                    sku_no=0,
                    specification_key="",
                    specifications={},
                    price=price,
                    cost_price=None,
                    market_price=market_price,
                    wholesale_prices=[],
                    weight_grams=None,
                    is_active=True,
                )
                inventory = InventoryAccount(
                    id=new_uuid7(),
                    sku_id=sku_id,
                    available=1,
                    reserved=0,
                    revision=1,
                )
                self.session.add(product)
                await self.session.flush()
                self.session.add(sku)
                await self.session.flush()
                self.session.add(inventory)
                for pos, img_id in enumerate(image_ids):
                    self.session.add(ProductImage(product_id=product_id, asset_id=img_id, position=pos))
                await self.session.flush()

                row.commit_status = "succeeded"
                row.target_entity_id = product_id
                row.commit_message = f"已创建直购商品（货号 {sn}，未封存下架态）"
                succeeded += 1
                out_rows.append(
                    ExcelCommitRowRead(
                        row_number=row.row_number,
                        business_key=sn,
                        commit_status="succeeded",
                        target_entity_id=product_id,
                        message=row.commit_message,
                    )
                )

            now = datetime.now(UTC)
            batch.status = "committed"
            batch.succeeded_rows = succeeded
            batch.skipped_rows = skipped
            batch.failed_rows = failed
            batch.committed_at = now
            batch.revision += 1
            await self.session.flush()
            return ExcelBatchCommitOut(
                batch_id=batch.id,
                kind="goods_import",
                status="committed",
                total_rows=batch.total_rows,
                succeeded_rows=succeeded,
                skipped_rows=skipped,
                failed_rows=failed,
                committed_at=now,
                rows=out_rows,
            )

        return await self._admin_write(
            action="excel.goods.commit",
            permission=PermissionCode.PRODUCTS_IMPORT,
            target_type="excel_import_batch",
            target_id=batch_id,
            changed_fields={"batch_id": str(batch_id)},
            operation=operation,
        )

    async def export_orders_xlsx(
        self,
        *,
        status: DirectOrderStatus | None = None,
        keyword: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        tz_offset_minutes: int = 480,
    ) -> tuple[str, bytes]:
        filters: list[ColumnElement[bool]] = [Order.order_mode == "direct_meetup"]
        if status is not None:
            filters.append(Order.status == status)
        tz = timezone(timedelta(minutes=tz_offset_minutes))
        if start_date is not None:
            start_dt = datetime.combine(start_date, time.min, tzinfo=tz).astimezone(UTC)
            filters.append(Order.created_at >= start_dt)
        if end_date is not None:
            end_dt = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
            filters.append(Order.created_at < end_dt)
        if keyword and keyword.strip():
            pattern = f"%{keyword.strip()}%"
            user_sub = select(User.id).where(or_(User.username.ilike(pattern), User.phone_e164.ilike(pattern)))
            item_sub = select(OrderItem.order_id).where(
                or_(OrderItem.product_name.ilike(pattern), OrderItem.goods_sn.ilike(pattern))
            )
            filters.append(
                or_(
                    Order.order_no.ilike(pattern),
                    Order.admin_remark.ilike(pattern),
                    Order.user_id.in_(user_sub),
                    Order.id.in_(item_sub),
                )
            )

        orders = list(
            (
                await self.session.scalars(
                    select(Order).where(*filters).order_by(Order.id.desc()).limit(_MAX_EXPORT_ROWS)
                )
            ).all()
        )
        order_ids = [o.id for o in orders]
        user_ids = list({o.user_id for o in orders})
        users_by_id = (
            {u.id: u for u in (await self.session.scalars(select(User).where(User.id.in_(user_ids)))).all()}
            if user_ids
            else {}
        )
        first_item_by_order: dict[UUID, OrderItem] = {}
        if order_ids:
            for item in (
                await self.session.scalars(
                    select(OrderItem).where(OrderItem.order_id.in_(order_ids)).order_by(OrderItem.id)
                )
            ).all():
                first_item_by_order.setdefault(item.order_id, item)

        headers = [
            "订单号",
            "下单时间",
            "会员用户名",
            "交收联系手机",
            "商品货号",
            "商品名称",
            "购买数量",
            "应付现金(HKD)",
            "抵扣积分",
            "会员等级",
            "订单状态",
            "运营备注",
        ]
        table_rows: list[list[str]] = []
        for order in orders:
            user = users_by_id.get(order.user_id)
            first_item = first_item_by_order.get(order.id)
            level_name = str(order.buyer_level_snapshot.get("level_name") or "普通会员")
            local_time = order.created_at.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")
            phone_val = (user.phone_e164 or "") if user else ""
            table_rows.append(
                [
                    order.order_no or str(order.id),
                    local_time,
                    user.username if user else "",
                    phone_val,
                    (first_item.goods_sn or first_item.sku_code) if first_item else "",
                    first_item.product_name if first_item else "",
                    str(first_item.quantity if first_item else 1),
                    f"{order.total_amount:.2f}",
                    str(order.points_used),
                    level_name,
                    _STATUS_LABEL_CN.get(order.status, order.status),
                    order.admin_remark,
                ]
            )

        xlsx_bytes = build_xlsx_bytes(
            sheet_name="直购订单导出",
            headers=headers,
            rows=table_rows,
            col_widths=[24, 20, 18, 18, 16, 30, 10, 15, 12, 14, 12, 24],
        )
        filename = f"ckcoral_direct_orders_{datetime.now(tz).strftime('%Y%m%d_%H%M%S')}.xlsx"
        return filename, xlsx_bytes

    async def preview_orders_import(
        self,
        *,
        filename: str,
        file_bytes: bytes,
    ) -> OrderExcelPreviewRead:
        try:
            raw_rows = parse_xlsx_rows(file_bytes)
        except XlsxFormatError as exc:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message=str(exc)) from exc

        if len(raw_rows) < 2:
            raise AppException(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message="订单回导表格至少需要 1 行表头和 1 行数据",
            )

        headers = raw_rows[0]
        col_map = _resolve_header_map(headers, _ORDER_HEADER_ALIASES)
        if "order_no" not in col_map or "status" not in col_map:
            raise AppException(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message="为防止错列事故，订单回导必须包含明确的「订单号」与「订单状态」表头，禁止无表头按列号导入",
            )

        has_level_col = "member_level" in col_map
        template_version = "orders_v1_10col" if has_level_col else "orders_legacy_9col"
        file_sha = hashlib.sha256(file_bytes).hexdigest()

        order_nos: list[str] = []
        for row in raw_rows[1:]:
            val = _cell(row, col_map["order_no"]).strip()
            if val:
                order_nos.append(val)

        orders_by_no: dict[str, Order] = {}
        if order_nos:
            for order in (
                await self.session.scalars(
                    select(Order).where(Order.order_mode == "direct_meetup", Order.order_no.in_(set(order_nos)))
                )
            ).all():
                if order.order_no:
                    orders_by_no[order.order_no] = order

        order_ids = [o.id for o in orders_by_no.values()]
        items_by_order: dict[UUID, OrderItem] = {}
        products_by_id: dict[UUID, Product] = {}
        if order_ids:
            all_items = list(
                (
                    await self.session.scalars(
                        select(OrderItem).where(OrderItem.order_id.in_(order_ids)).order_by(OrderItem.id)
                    )
                ).all()
            )
            for item in all_items:
                items_by_order.setdefault(item.order_id, item)
            product_ids = list({item.product_id for item in items_by_order.values()})
            if product_ids:
                products_by_id = {
                    p.id: p
                    for p in (await self.session.scalars(select(Product).where(Product.id.in_(product_ids)))).all()
                }

        batch_id = new_uuid7()
        seen_order_nos: set[str] = set()
        preview_rows: list[OrderExcelPreviewRowRead] = []
        db_rows: list[ExcelImportRow] = []
        warnings: list[str] = []
        valid_count = 0
        skip_count = 0
        invalid_count = 0

        for offset, row in enumerate(raw_rows[1:], start=2):
            if all(not cell.strip() for cell in row):
                continue
            order_no = _cell(row, col_map["order_no"]).strip()
            status_raw = _cell(row, col_map["status"]).strip()
            level_col_val = _cell(row, col_map.get("member_level")).strip() or None
            remark_col_val = _cell(row, col_map.get("admin_remark")).strip() if "admin_remark" in col_map else None

            if not order_no:
                invalid_count += 1
                msg = "订单号为空"
                preview_rows.append(
                    OrderExcelPreviewRowRead(
                        row_number=offset,
                        order_no="",
                        order_id=None,
                        current_status=None,
                        target_status=None,
                        member_level_column_value=level_col_val,
                        estimated_points_change=0,
                        will_relist_product=None,
                        admin_remark_update=remark_col_val,
                        preview_status="invalid",
                        message=msg,
                    )
                )
                db_rows.append(
                    ExcelImportRow(
                        id=new_uuid7(),
                        batch_id=batch_id,
                        row_number=offset,
                        business_key="",
                        preview_status="invalid",
                        commit_status="pending",
                        parsed_payload={},
                        preview_message=msg,
                        commit_message="",
                    )
                )
                continue

            if order_no in seen_order_nos:
                invalid_count += 1
                msg = f"表格中存在重复订单号「{order_no}」"
                preview_rows.append(
                    OrderExcelPreviewRowRead(
                        row_number=offset,
                        order_no=order_no,
                        order_id=None,
                        current_status=None,
                        target_status=None,
                        member_level_column_value=level_col_val,
                        estimated_points_change=0,
                        will_relist_product=None,
                        admin_remark_update=remark_col_val,
                        preview_status="invalid",
                        message=msg,
                    )
                )
                db_rows.append(
                    ExcelImportRow(
                        id=new_uuid7(),
                        batch_id=batch_id,
                        row_number=offset,
                        business_key=order_no[:120],
                        preview_status="invalid",
                        commit_status="pending",
                        parsed_payload={},
                        preview_message=msg,
                        commit_message="",
                    )
                )
                continue
            seen_order_nos.add(order_no)

            target_status = _STATUS_TEXT_MAP.get(status_raw.lower()) or _STATUS_TEXT_MAP.get(status_raw)
            matched_order = orders_by_no.get(order_no)
            if matched_order is None:
                invalid_count += 1
                msg = f"未找到直购订单「{order_no}」"
                preview_rows.append(
                    OrderExcelPreviewRowRead(
                        row_number=offset,
                        order_no=order_no,
                        order_id=None,
                        current_status=None,
                        target_status=target_status,
                        member_level_column_value=level_col_val,
                        estimated_points_change=0,
                        will_relist_product=None,
                        admin_remark_update=remark_col_val,
                        preview_status="invalid",
                        message=msg,
                    )
                )
                db_rows.append(
                    ExcelImportRow(
                        id=new_uuid7(),
                        batch_id=batch_id,
                        row_number=offset,
                        business_key=order_no[:120],
                        preview_status="invalid",
                        commit_status="pending",
                        parsed_payload={},
                        preview_message=msg,
                        commit_message="",
                    )
                )
                continue

            if target_status is None:
                invalid_count += 1
                msg = f"目标状态「{status_raw}」非法（可能发生列错位，仅接受 待交易/已完成/已取消）"
                preview_rows.append(
                    OrderExcelPreviewRowRead(
                        row_number=offset,
                        order_no=order_no,
                        order_id=matched_order.id,
                        current_status=matched_order.status,
                        target_status=None,
                        member_level_column_value=level_col_val,
                        estimated_points_change=0,
                        will_relist_product=None,
                        admin_remark_update=remark_col_val,
                        preview_status="invalid",
                        message=msg,
                    )
                )
                db_rows.append(
                    ExcelImportRow(
                        id=new_uuid7(),
                        batch_id=batch_id,
                        row_number=offset,
                        business_key=order_no[:120],
                        preview_status="invalid",
                        commit_status="pending",
                        parsed_payload={},
                        preview_message=msg[:300],
                        commit_message="",
                        target_entity_id=matched_order.id,
                    )
                )
                continue

            matched_item = items_by_order.get(matched_order.id)
            product = products_by_id.get(matched_item.product_id) if matched_item else None
            estimated_points = 0
            will_relist: bool | None = None
            preview_status: ExcelPreviewRowStatus
            if target_status == matched_order.status:
                if remark_col_val is not None and remark_col_val != matched_order.admin_remark:
                    preview_status = "ready"
                    valid_count += 1
                    msg = "状态未变，仅更新订单运营备注"
                else:
                    preview_status = "skip"
                    skip_count += 1
                    msg = f"订单已处于「{_STATUS_LABEL_CN.get(matched_order.status, matched_order.status)}」，无需变更"
            elif matched_order.status != "pending_meetup":
                preview_status = "skip"
                skip_count += 1
                msg = f"订单已是终态「{_STATUS_LABEL_CN.get(matched_order.status, matched_order.status)}」，禁止逆向修改为「{_STATUS_LABEL_CN[target_status]}」"
            elif target_status == "completed":
                ratio = matched_item.points_earn_ratio_snapshot if matched_item else Decimal("0")
                estimated_points = int((matched_order.total_amount * ratio).to_integral_value(rounding=ROUND_HALF_UP))
                item_mode = str(
                    ((matched_item.category_snapshot or {}).get("purchase_mode") if matched_item else None)
                    or "single_direct"
                )
                qty = matched_item.quantity if matched_item else 1
                will_relist = False
                preview_status = "ready"
                valid_count += 1
                if item_mode == "normal_goods":
                    msg = f"将确认当面成交（{qty} 件），预计赠分 +{estimated_points}，正常物品保持原在售态"
                else:
                    msg = f"将确认当面成交，预计赠分 +{estimated_points}，商品永久标记已售"
            else:
                estimated_points = int(matched_order.points_used)
                item_mode = str(
                    ((matched_item.category_snapshot or {}).get("purchase_mode") if matched_item else None)
                    or "single_direct"
                )
                qty = matched_item.quantity if matched_item else 1
                preview_status = "ready"
                valid_count += 1
                if item_mode == "normal_goods":
                    will_relist = False
                    msg = f"将客服取消订单，预计返还抵扣积分 +{estimated_points}，并回补 {qty} 件可用库存"
                else:
                    will_relist = bool(product is not None and not product.is_batch_sealed and not product.is_sold_out)
                    relist_hint = "并恢复在售" if will_relist else "（商品已封存，保持下架锁定）"
                    msg = f"将客服取消订单，预计返还抵扣积分 +{estimated_points}，{relist_hint}"

            parsed_payload: dict[str, object] = (
                {
                    "order_id": str(matched_order.id),
                    "order_no": order_no,
                    "current_status": matched_order.status,
                    "target_status": target_status,
                    "admin_remark": remark_col_val,
                }
                if preview_status == "ready"
                else {}
            )

            preview_rows.append(
                OrderExcelPreviewRowRead(
                    row_number=offset,
                    order_no=order_no,
                    order_id=matched_order.id,
                    current_status=matched_order.status,
                    target_status=target_status,
                    member_level_column_value=level_col_val,
                    estimated_points_change=estimated_points,
                    will_relist_product=will_relist,
                    admin_remark_update=remark_col_val,
                    preview_status=preview_status,
                    message=msg,
                )
            )
            db_rows.append(
                ExcelImportRow(
                    id=new_uuid7(),
                    batch_id=batch_id,
                    row_number=offset,
                    business_key=order_no[:120],
                    preview_status=preview_status,
                    commit_status="pending",
                    parsed_payload=parsed_payload,
                    preview_message=msg[:300],
                    commit_message="",
                    target_entity_id=matched_order.id,
                )
            )

        batch = ExcelImportBatch(
            id=batch_id,
            kind="orders_import",
            status="previewed",
            template_version=template_version,
            original_filename=filename[:255] or "orders.xlsx",
            file_sha256=file_sha,
            total_rows=len(db_rows),
            valid_rows=valid_count,
            invalid_rows=invalid_count,
            succeeded_rows=0,
            skipped_rows=0,
            failed_rows=0,
            summary_json={"skip_rows": skip_count, "warnings": warnings[:50]},
            operator_id=self.actor_id,
            revision=1,
        )
        async with transaction_scope(self.session):
            self.session.add(batch)
            await self.session.flush()
            self.session.add_all(db_rows)
            await self.session.flush()

        return OrderExcelPreviewRead(
            batch_id=batch_id,
            template_version=template_version,
            original_filename=batch.original_filename,
            total_rows=len(preview_rows),
            valid_rows=valid_count,
            skip_rows=skip_count,
            invalid_rows=invalid_count,
            warnings=warnings[:50],
            rows=preview_rows,
        )

    async def commit_orders_import(self, batch_id: UUID) -> ExcelBatchCommitOut:
        async def operation() -> ExcelBatchCommitOut:
            batch = (
                await self.session.scalars(
                    select(ExcelImportBatch)
                    .where(ExcelImportBatch.id == batch_id, ExcelImportBatch.kind == "orders_import")
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if batch is None:
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="订单回导预检批次不存在")
            if batch.status != "previewed":
                raise AppException(
                    status_code=409,
                    code=ErrorCode.STATE_CONFLICT,
                    message=f"该回导批次当前状态为 {batch.status}，不可重复提交",
                )

            rows = list(
                (
                    await self.session.scalars(
                        select(ExcelImportRow)
                        .where(ExcelImportRow.batch_id == batch.id)
                        .order_by(ExcelImportRow.row_number.asc())
                        .with_for_update()
                    )
                ).all()
            )
            assert self.actor_id is not None
            direct_engine = DirectCommerceService(self.session, actor_id=self.actor_id)

            succeeded = 0
            skipped = 0
            failed = 0
            out_rows: list[ExcelCommitRowRead] = []

            for row in rows:
                if row.preview_status != "ready":
                    row.commit_status = "skipped"
                    row.commit_message = row.preview_message or "预检跳过或非法"
                    skipped += 1
                    out_rows.append(
                        ExcelCommitRowRead(
                            row_number=row.row_number,
                            business_key=row.business_key,
                            commit_status="skipped",
                            target_entity_id=row.target_entity_id,
                            message=row.commit_message,
                        )
                    )
                    continue

                payload = row.parsed_payload
                order_id = UUID(str(payload["order_id"]))
                target_status = str(payload["target_status"])
                admin_remark = cast(str | None, payload.get("admin_remark"))

                # 先按唯一核心引擎执行状态流转（成交或取消），再同步可选备注，严禁覆写会员档案。
                outcome: ExcelCommitRowStatus
                msg: str
                if target_status == "completed":
                    res = await direct_engine.complete_order_in_open_transaction(
                        order_id,
                        admin_id=self.actor_id,
                        operation_source="excel_import",
                        batch_id=batch.id,
                        reason=f"Excel 回导批次 {batch.id} 确认当面成交",
                    )
                    outcome = cast(ExcelCommitRowStatus, res.outcome)
                    msg = res.message
                elif target_status == "cancelled":
                    res = await direct_engine.cancel_order_in_open_transaction(
                        order_id,
                        admin_id=self.actor_id,
                        operation_source="excel_import",
                        batch_id=batch.id,
                        reason=f"Excel 回导批次 {batch.id} 客服取消",
                    )
                    outcome = cast(ExcelCommitRowStatus, res.outcome)
                    msg = res.message
                else:
                    outcome = "succeeded"
                    msg = "状态保持不变"

                if admin_remark is not None and outcome != "failed":
                    order_obj = (
                        await self.session.scalars(select(Order).where(Order.id == order_id).with_for_update())
                    ).one_or_none()
                    if order_obj is not None and order_obj.admin_remark != admin_remark[:500]:
                        order_obj.admin_remark = admin_remark[:500]
                        order_obj.revision += 1
                        if outcome == "skipped":
                            outcome = "succeeded"
                            msg = "仅更新订单运营备注"

                row.commit_status = outcome
                row.commit_message = msg[:300]
                if outcome == "succeeded":
                    succeeded += 1
                elif outcome == "skipped":
                    skipped += 1
                else:
                    failed += 1
                out_rows.append(
                    ExcelCommitRowRead(
                        row_number=row.row_number,
                        business_key=row.business_key,
                        commit_status=outcome,
                        target_entity_id=order_id,
                        message=row.commit_message,
                    )
                )

            now = datetime.now(UTC)
            batch.status = "committed"
            batch.succeeded_rows = succeeded
            batch.skipped_rows = skipped
            batch.failed_rows = failed
            batch.committed_at = now
            batch.revision += 1
            await self.session.flush()
            return ExcelBatchCommitOut(
                batch_id=batch.id,
                kind="orders_import",
                status="committed",
                total_rows=batch.total_rows,
                succeeded_rows=succeeded,
                skipped_rows=skipped,
                failed_rows=failed,
                committed_at=now,
                rows=out_rows,
            )

        return await self._admin_write(
            action="excel.orders.commit",
            permission=PermissionCode.ORDERS_IMPORT,
            target_type="excel_import_batch",
            target_id=batch_id,
            changed_fields={"batch_id": str(batch_id)},
            operation=operation,
        )

    async def list_batches(
        self, *, kind: ExcelBatchKind | None = None, page: int = 1, page_size: int = 20
    ) -> PageResult[ExcelBatchHistoryRead]:
        filters: list[ColumnElement[bool]] = []
        if kind is not None:
            filters.append(ExcelImportBatch.kind == kind)
        total = int(
            (await self.session.scalar(select(func.count()).select_from(ExcelImportBatch).where(*filters))) or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(ExcelImportBatch)
                    .where(*filters)
                    .order_by(ExcelImportBatch.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return PageResult.create(
            items=[ExcelBatchHistoryRead.model_validate(item) for item in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_new_order_notice(self) -> DirectOrderNoticeCountRead:
        if self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        cursor = (
            await self.session.scalars(
                select(AdminOrderNoticeCursor).where(AdminOrderNoticeCursor.admin_id == self.actor_id)
            )
        ).one_or_none()
        last_read = cursor.last_read_at if cursor is not None else None

        total_row = (
            await self.session.execute(
                select(func.count(Order.id), func.max(Order.created_at)).where(
                    Order.order_mode == "direct_meetup",
                    Order.status == "pending_meetup",
                )
            )
        ).one()
        total_pending = int(total_row[0] or 0)
        latest_at = cast(datetime | None, total_row[1])

        if last_read is None:
            new_pending = total_pending
        else:
            new_pending = int(
                (
                    await self.session.scalar(
                        select(func.count(Order.id)).where(
                            Order.order_mode == "direct_meetup",
                            Order.status == "pending_meetup",
                            Order.created_at > last_read,
                        )
                    )
                )
                or 0
            )
        return DirectOrderNoticeCountRead(
            new_pending_count=new_pending,
            total_pending_count=total_pending,
            last_read_at=last_read,
            latest_order_at=latest_at,
        )

    async def mark_orders_read(self) -> DirectOrderMarkReadOut:
        if self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        now = datetime.now(UTC)
        async with transaction_scope(self.session):
            cursor = (
                await self.session.scalars(
                    select(AdminOrderNoticeCursor)
                    .where(AdminOrderNoticeCursor.admin_id == self.actor_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if cursor is None:
                self.session.add(AdminOrderNoticeCursor(id=new_uuid7(), admin_id=self.actor_id, last_read_at=now))
            else:
                cursor.last_read_at = now
            await self.session.flush()
            total_pending = int(
                (
                    await self.session.scalar(
                        select(func.count(Order.id)).where(
                            Order.order_mode == "direct_meetup",
                            Order.status == "pending_meetup",
                        )
                    )
                )
                or 0
            )
        return DirectOrderMarkReadOut(last_read_at=now, total_pending_count=total_pending)

    async def direct_sales_dashboard(
        self,
        *,
        granularity: SalesGranularity = "day",
        days: int = 30,
        tz_offset_minutes: int = 480,
    ) -> DirectSalesDashboardRead:
        tz = timezone(timedelta(minutes=tz_offset_minutes))
        today_local = datetime.now(tz).date()
        start_local = today_local - timedelta(days=days - 1)
        start_utc = datetime.combine(start_local, time.min, tzinfo=tz).astimezone(UTC)

        orders = list(
            (
                await self.session.scalars(
                    select(Order).where(
                        Order.order_mode == "direct_meetup",
                        Order.created_at >= start_utc,
                    )
                )
            ).all()
        )

        # 预先构造连续时间桶，保证空日期也能准确呈现 0 值趋势。
        buckets_map: dict[str, dict[str, object]] = {}
        ordered_labels: list[str] = []
        cursor_day = start_local
        while cursor_day <= today_local:
            if granularity == "week":
                iso_year, iso_week, _ = cursor_day.isocalendar()
                label = f"{iso_year}-W{iso_week:02d}"
            else:
                label = cursor_day.isoformat()
            if label not in buckets_map:
                buckets_map[label] = {
                    "completed_count": 0,
                    "completed_amount": Decimal("0.00"),
                    "pending_count": 0,
                    "pending_amount": Decimal("0.00"),
                    "cancelled_count": 0,
                }
                ordered_labels.append(label)
            cursor_day += timedelta(days=1)

        completed_count_sum = 0
        completed_amount_sum = Decimal("0.00")
        pending_count_sum = 0
        pending_amount_sum = Decimal("0.00")
        cancelled_count_sum = 0

        for order in orders:
            ref_time = order.completed_at if order.status == "completed" and order.completed_at else order.created_at
            local_day = ref_time.astimezone(tz).date()
            if granularity == "week":
                iso_year, iso_week, _ = local_day.isocalendar()
                label = f"{iso_year}-W{iso_week:02d}"
            else:
                label = local_day.isoformat()
            bucket = buckets_map.get(label)
            if bucket is None:
                continue
            if order.status == "completed":
                bucket["completed_count"] = cast(int, bucket["completed_count"]) + 1
                bucket["completed_amount"] = cast(Decimal, bucket["completed_amount"]) + order.total_amount
                completed_count_sum += 1
                completed_amount_sum += order.total_amount
            elif order.status == "pending_meetup":
                bucket["pending_count"] = cast(int, bucket["pending_count"]) + 1
                bucket["pending_amount"] = cast(Decimal, bucket["pending_amount"]) + order.total_amount
                pending_count_sum += 1
                pending_amount_sum += order.total_amount
            elif order.status == "cancelled":
                bucket["cancelled_count"] = cast(int, bucket["cancelled_count"]) + 1
                cancelled_count_sum += 1

        buckets = [
            DirectSalesBucketRead(
                bucket_label=label,
                completed_count=cast(int, buckets_map[label]["completed_count"]),
                completed_amount=cast(Decimal, buckets_map[label]["completed_amount"]),
                pending_count=cast(int, buckets_map[label]["pending_count"]),
                pending_amount=cast(Decimal, buckets_map[label]["pending_amount"]),
                cancelled_count=cast(int, buckets_map[label]["cancelled_count"]),
            )
            for label in ordered_labels
        ]
        return DirectSalesDashboardRead(
            granularity=granularity,
            days=days,
            completed_count_sum=completed_count_sum,
            completed_amount_sum=completed_amount_sum,
            pending_count_sum=pending_count_sum,
            pending_amount_sum=pending_amount_sum,
            cancelled_count_sum=cancelled_count_sum,
            buckets=buckets,
        )


__all__ = ["DirectExcelOpsService", "ExcelBatchStatus"]
