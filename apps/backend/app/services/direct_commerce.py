"""CK Coral 单件直购、批次封存、商品视频与三入口统一当面成交/取消应用用例服务。"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, TypeVar, cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.db.models.asset import Asset
from app.db.models.distribution import MemberLevel, MemberProfile, PointsAccount, PointsLedger
from app.db.models.identity import User
from app.db.models.inventory import InventoryAccount
from app.db.models.order import Order, OrderEvent, OrderItem
from app.db.models.product import Category, Product, ProductExtraCategory, ProductImage, ProductSku
from app.db.transaction import transaction_scope
from app.domains.admin.permissions import PermissionCode
from app.domains.assets.schemas import UploadScene
from app.domains.inventory.service import InventoryService
from app.domains.membership.service import MembershipService
from app.services.admin_audit import AdminAuditCoordinator
from app.services.customer_accounts import CustomerAccountsService
from app.services.direct_commerce_schemas import (
    AdminDirectOrderFilters,
    AdminDirectOrderPage,
    BatchSealIn,
    BatchSealOut,
    CategoryPointsRatioRead,
    CategoryPointsRatioUpdateIn,
    CategoryPurchaseMode,
    DirectOrderActionIn,
    DirectOrderBatchActionIn,
    DirectOrderBatchItemResult,
    DirectOrderBatchResult,
    DirectOrderCreateIn,
    DirectOrderDetailRead,
    DirectOrderEventRead,
    DirectOrderRead,
    DirectOrderRemarkIn,
    DirectOrderStatus,
    DirectOrderSummaryRead,
    DirectProductCardRead,
    DirectProductDetailRead,
    DirectProductGalleryItem,
    DirectProductMetaUpdateIn,
    OpenSaleExecuteIn,
    OpenSaleExecuteOut,
    OpenSalePreviewRead,
    OperationSource,
)

T = TypeVar("T")
_CENT = Decimal("0.01")


def _generate_order_no(now: datetime) -> str:
    return f"CK{now.strftime('%Y%m%d%H%M%S')}{secrets.randbelow(1_000_000):06d}"


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


class DirectCommerceService:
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

    async def _descendant_category_ids(self, root_id: UUID) -> set[UUID]:
        all_cats = list((await self.session.scalars(select(Category).where(Category.is_active.is_(True)))).all())
        children: dict[UUID | None, list[UUID]] = {}
        active_ids: set[UUID] = set()
        for cat in all_cats:
            active_ids.add(cat.id)
            children.setdefault(cat.parent_id, []).append(cat.id)
        if root_id not in active_ids:
            return set()
        result: set[UUID] = {root_id}
        stack = [root_id]
        while stack:
            current = stack.pop()
            for child in children.get(current, []):
                if child not in result:
                    result.add(child)
                    stack.append(child)
        return result

    async def _build_product_cards(self, products: list[Product]) -> list[DirectProductCardRead]:
        if not products:
            return []
        product_ids = [item.id for item in products]
        category_ids = list({item.category_id for item in products})
        categories = {
            cat.id: cat
            for cat in (await self.session.scalars(select(Category).where(Category.id.in_(category_ids)))).all()
        }
        skus = list(
            (
                await self.session.scalars(
                    select(ProductSku)
                    .where(ProductSku.product_id.in_(product_ids), ProductSku.archived_at.is_(None))
                    .order_by(ProductSku.sku_no, ProductSku.id)
                )
            ).all()
        )
        primary_sku_by_product: dict[UUID, ProductSku] = {}
        for sku in skus:
            primary_sku_by_product.setdefault(sku.product_id, sku)

        sku_ids = [sku.id for sku in primary_sku_by_product.values()]
        inventory_by_sku: dict[UUID, InventoryAccount] = {}
        if sku_ids:
            inventory_by_sku = {
                inv.sku_id: inv
                for inv in (
                    await self.session.scalars(select(InventoryAccount).where(InventoryAccount.sku_id.in_(sku_ids)))
                ).all()
            }

        images = list(
            (
                await self.session.scalars(
                    select(ProductImage)
                    .where(ProductImage.product_id.in_(product_ids))
                    .order_by(ProductImage.product_id, ProductImage.position)
                )
            ).all()
        )
        first_image_asset_by_product: dict[UUID, UUID] = {}
        for img in images:
            first_image_asset_by_product.setdefault(img.product_id, img.asset_id)

        asset_ids = list(
            {
                *first_image_asset_by_product.values(),
                *(item.video_asset_id for item in products if item.video_asset_id is not None),
            }
        )
        assets_by_id: dict[UUID, Asset] = {}
        if asset_ids:
            assets_by_id = {
                asset.id: asset
                for asset in (await self.session.scalars(select(Asset).where(Asset.id.in_(asset_ids)))).all()
            }

        cards: list[DirectProductCardRead] = []
        for product in products:
            primary_sku = primary_sku_by_product.get(product.id)
            inv = inventory_by_sku.get(primary_sku.id) if primary_sku else None
            available = inv.available if inv else 0
            cover_asset = (
                assets_by_id.get(first_image_asset_by_product[product.id])
                if product.id in first_image_asset_by_product
                else None
            )
            video_asset = assets_by_id.get(product.video_asset_id) if product.video_asset_id else None
            cat = categories.get(product.category_id)
            purchase_mode = cast(
                CategoryPurchaseMode,
                cat.purchase_mode
                if cat and cat.purchase_mode in ("single_direct", "normal_goods")
                else "single_direct",
            )
            can_buy = (
                product.status == "on_sale"
                and not product.is_batch_sealed
                and not product.is_sold_out
                and (cat is None or cat.is_active)
                and primary_sku is not None
                and primary_sku.is_active
                and available > 0
            )
            cards.append(
                DirectProductCardRead(
                    id=product.id,
                    sn=product.sn or (primary_sku.code if primary_sku else None),
                    name=product.name,
                    category_id=product.category_id,
                    category_name=cat.name if cat else "",
                    purchase_mode=purchase_mode,
                    price=primary_sku.price if primary_sku else Decimal("0.00"),
                    market_price=primary_sku.market_price if primary_sku else None,
                    currency="HKD",
                    thumb_url=(cover_asset.thumb_url or cover_asset.url) if cover_asset else None,
                    detail_image_url=(cover_asset.detail_url or cover_asset.url) if cover_asset else None,
                    original_image_url=cover_asset.url if cover_asset else None,
                    has_video=video_asset is not None,
                    video_url=video_asset.url if video_asset else None,
                    status=product.status,
                    is_batch_sealed=product.is_batch_sealed,
                    is_sold_out=product.is_sold_out,
                    batch_code=product.batch_code,
                    available_stock=available,
                    can_buy=can_buy,
                    created_at=product.created_at,
                )
            )
        return cards

    async def public_product_page(
        self,
        *,
        page: int,
        page_size: int,
        category_id: UUID | None = None,
        search: str | None = None,
        include_unavailable: bool = False,
    ) -> PageResult[DirectProductCardRead]:
        filters = [Product.sale_mode == "direct_meetup"]
        if not include_unavailable:
            filters.extend(
                (
                    Product.status == "on_sale",
                    Product.is_batch_sealed.is_(False),
                    Product.is_sold_out.is_(False),
                )
            )
        if category_id is not None:
            descendants = await self._descendant_category_ids(category_id)
            if not descendants:
                return PageResult.create(items=[], total=0, page=page, page_size=page_size)
            extra_subquery = select(ProductExtraCategory.product_id).where(
                ProductExtraCategory.category_id.in_(descendants)
            )
            filters.append(or_(Product.category_id.in_(descendants), Product.id.in_(extra_subquery)))
        if search:
            pattern = f"%{search.strip()}%"
            sku_match = select(ProductSku.product_id).where(
                ProductSku.archived_at.is_(None), ProductSku.code.ilike(pattern)
            )
            filters.append(or_(Product.name.ilike(pattern), Product.sn.ilike(pattern), Product.id.in_(sku_match)))

        total = int((await self.session.scalar(select(func.count()).select_from(Product).where(*filters))) or 0)
        rows = list(
            (
                await self.session.scalars(
                    select(Product)
                    .where(*filters)
                    .order_by(Product.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        cards = await self._build_product_cards(rows)
        return PageResult.create(items=cards, total=total, page=page, page_size=page_size)

    async def public_product_detail(self, product_id: UUID) -> DirectProductDetailRead:
        product = (
            await self.session.scalars(
                select(Product).where(Product.id == product_id, Product.sale_mode == "direct_meetup")
            )
        ).one_or_none()
        if product is None:
            raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
        card = (await self._build_product_cards([product]))[0]
        cat = (await self.session.scalars(select(Category).where(Category.id == product.category_id))).one_or_none()
        extra_ids = list(
            (
                await self.session.scalars(
                    select(ProductExtraCategory.category_id).where(ProductExtraCategory.product_id == product.id)
                )
            ).all()
        )
        img_rows = list(
            (
                await self.session.scalars(
                    select(ProductImage).where(ProductImage.product_id == product.id).order_by(ProductImage.position)
                )
            ).all()
        )
        asset_ids = [item.asset_id for item in img_rows]
        assets = (
            {
                asset.id: asset
                for asset in (await self.session.scalars(select(Asset).where(Asset.id.in_(asset_ids)))).all()
            }
            if asset_ids
            else {}
        )
        gallery = [
            DirectProductGalleryItem(
                asset_id=item.asset_id,
                url=assets[item.asset_id].url,
                detail_url=assets[item.asset_id].detail_url or assets[item.asset_id].url,
                thumb_url=assets[item.asset_id].thumb_url or assets[item.asset_id].url,
            )
            for item in img_rows
            if item.asset_id in assets
        ]
        return DirectProductDetailRead(
            **card.model_dump(),
            description=product.description,
            extra_category_ids=extra_ids,
            gallery=gallery,
            points_earn_ratio=cat.points_earn_ratio if cat else Decimal("0.0000"),
        )

    async def _to_order_read(self, order: Order) -> DirectOrderRead:
        user = (await self.session.scalars(select(User).where(User.id == order.user_id))).one()
        item = (
            await self.session.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id))
        ).first()
        level_name = cast(str | None, order.buyer_level_snapshot.get("level_name"))
        original = (
            order.original_amount
            if order.original_amount is not None
            else order.items_amount + order.rank_discount_amount
        )
        raw_mode = item.category_snapshot.get("purchase_mode") if item else None
        order_purchase_mode: CategoryPurchaseMode = "normal_goods" if raw_mode == "normal_goods" else "single_direct"
        return DirectOrderRead(
            id=order.id,
            order_no=order.order_no,
            user_id=order.user_id,
            username=user.username,
            phone_masked=user.phone_masked,
            member_level_name=level_name,
            status=cast(DirectOrderStatus, order.status),
            currency=cast(Literal["HKD", "CNY"], order.currency),
            original_amount=original,
            rank_discount_amount=order.rank_discount_amount,
            items_amount=order.items_amount,
            points_used=order.points_used,
            points_discount_amount=order.points_discount_amount,
            freight_amount=order.freight_amount,
            total_amount=order.total_amount,
            product_id=item.product_id if item else None,
            goods_sn=(item.goods_sn or item.sku_code) if item else None,
            product_name=item.product_name if item else None,
            goods_image_url=item.goods_image_url if item else None,
            purchase_mode=order_purchase_mode,
            quantity=item.quantity if item else 1,
            unit_price=item.unit_price if item else order.items_amount,
            points_earn_ratio=item.points_earn_ratio_snapshot if item else Decimal("0.0000"),
            admin_remark=order.admin_remark,
            completed_at=order.completed_at,
            completed_by_id=order.completed_by_id,
            cancelled_at=order.cancelled_at,
            cancelled_by_id=order.cancelled_by_id,
            cancel_reason=order.cancel_reason,
            revision=order.revision,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )

    async def create_direct_order(self, *, user_id: UUID, payload: DirectOrderCreateIn) -> DirectOrderRead:
        quantity = payload.quantity
        request_hash = hashlib.sha256(f"direct-buy:{payload.product_id}:{quantity}".encode()).hexdigest()
        async with transaction_scope(self.session):
            existing = (
                await self.session.scalars(
                    select(Order).where(Order.user_id == user_id, Order.request_id == payload.request_id)
                )
            ).one_or_none()
            if existing is not None:
                if existing.request_hash != request_hash or existing.order_mode != "direct_meetup":
                    raise AppException(
                        status_code=409, code=ErrorCode.ORDER_REQUEST_CONFLICT, message="幂等请求号已用于其他订单"
                    )
                return await self._to_order_read(existing)

            user = (
                await self.session.scalars(
                    select(User)
                    .where(User.id == user_id)
                    .with_for_update(key_share=True)
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if user is None or user.deleted_at is not None or not user.is_active:
                raise AppException(
                    status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="当前会员账号不可下单"
                )

            await CustomerAccountsService(self.session).initialize_in_open_transaction(user_id)

            product = (
                await self.session.scalars(
                    select(Product)
                    .where(Product.id == payload.product_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if product is None or product.sale_mode != "direct_meetup":
                raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="产品不存在")
            if product.status != "on_sale" or product.is_batch_sealed or product.is_sold_out:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.ORDER_STOCK_REJECTED,
                    message="产品已被抢购或暂不可售，请选择其他产品",
                )

            sku = (
                await self.session.scalars(
                    select(ProductSku)
                    .where(
                        ProductSku.product_id == product.id,
                        ProductSku.archived_at.is_(None),
                        ProductSku.is_active.is_(True),
                    )
                    .order_by(ProductSku.sku_no, ProductSku.id)
                    .with_for_update()
                )
            ).first()
            if sku is None:
                raise AppException(status_code=409, code=ErrorCode.SKU_NOT_FOUND, message="商品缺少有效可售规格")

            category = (
                await self.session.scalars(select(Category).where(Category.id == product.category_id))
            ).one_or_none()
            if category is None or not category.is_active:
                raise AppException(status_code=409, code=ErrorCode.CATEGORY_UNAVAILABLE, message="商品所属分类已停用")

            purchase_mode = cast(
                CategoryPurchaseMode,
                category.purchase_mode
                if category.purchase_mode in ("single_direct", "normal_goods")
                else "single_direct",
            )
            if purchase_mode == "single_direct" and quantity != 1:
                raise AppException(
                    status_code=422,
                    code=ErrorCode.VALIDATION_ERROR,
                    message="单件直购分类下的商品每次仅限购买 1 件",
                )
            if (
                purchase_mode == "normal_goods"
                and product.purchase_limit_quantity > 0
                and quantity > product.purchase_limit_quantity
            ):
                raise AppException(
                    status_code=409,
                    code=ErrorCode.ORDER_STOCK_REJECTED,
                    message=f"单次购买数量不能超过限购上限 {product.purchase_limit_quantity} 件",
                )

            inv_account = (
                await self.session.scalars(
                    select(InventoryAccount).where(InventoryAccount.sku_id == sku.id).with_for_update()
                )
            ).one_or_none()
            available_stock = inv_account.available if inv_account is not None else 0
            if available_stock < quantity:
                if purchase_mode == "normal_goods":
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.ORDER_STOCK_REJECTED,
                        message=f"库存不足，当前剩余 {available_stock} 件，请刷新后重选数量",
                    )
                raise AppException(
                    status_code=409,
                    code=ErrorCode.ORDER_STOCK_REJECTED,
                    message="产品已被抢购或暂不可售，请选择其他产品",
                )

            profile = (
                await self.session.scalars(
                    select(MemberProfile).where(MemberProfile.user_id == user_id).with_for_update()
                )
            ).one_or_none()
            discount_factor = Decimal("1.000000")
            level_id: UUID | None = None
            level_name = "普通会员"
            if profile is not None and profile.level_id is not None:
                level = (
                    await self.session.scalars(select(MemberLevel).where(MemberLevel.id == profile.level_id))
                ).one_or_none()
                if level is None or not level.is_active:
                    raise AppException(
                        status_code=409, code=ErrorCode.STATE_CONFLICT, message="会员等级配置异常或已停用，请联系客服"
                    )
                if level.discount_factor <= Decimal("0") or level.discount_factor > Decimal("1"):
                    raise AppException(
                        status_code=409, code=ErrorCode.STATE_CONFLICT, message="会员等级折扣配置越界，拒绝异常报价"
                    )
                discount_factor = level.discount_factor
                level_id = level.id
                level_name = level.name

            points_account = (
                await self.session.scalars(
                    select(PointsAccount).where(PointsAccount.user_id == user_id).with_for_update()
                )
            ).one()

            unit_original = _quantize_money(sku.price)
            original_amount = _quantize_money(unit_original * quantity)
            unit_discounted = _quantize_money(unit_original * discount_factor)
            discounted_amount = _quantize_money(unit_discounted * quantity)
            rank_discount_amount = original_amount - discounted_amount
            max_deduct_points = int(discounted_amount)
            points_used = (
                min(points_account.available_points, max_deduct_points) if points_account.available_points > 0 else 0
            )
            points_discount_amount = _quantize_money(Decimal(points_used))
            payable_amount = discounted_amount - points_discount_amount

            now = datetime.now(UTC)
            order_id = new_uuid7()
            order_no = _generate_order_no(now)
            first_img = (
                await self.session.scalars(
                    select(ProductImage).where(ProductImage.product_id == product.id).order_by(ProductImage.position)
                )
            ).first()
            cover_url: str | None = None
            if first_img is not None:
                asset = (await self.session.scalars(select(Asset).where(Asset.id == first_img.asset_id))).one_or_none()
                if asset is not None:
                    cover_url = asset.thumb_url or asset.url

            order = Order(
                id=order_id,
                user_id=user_id,
                request_id=payload.request_id,
                request_hash=request_hash,
                quote_fingerprint=hashlib.sha256(
                    f"{product.id}:{sku.id}:{quantity}:{original_amount}:{discount_factor}:{points_used}".encode()
                ).hexdigest(),
                order_no=order_no,
                order_mode="direct_meetup",
                product_type=product.product_type,
                status="pending_meetup",
                currency="HKD",
                original_amount=original_amount,
                rank_discount_amount=rank_discount_amount,
                points_used=points_used,
                points_discount_amount=points_discount_amount,
                items_amount=discounted_amount,
                freight_amount=Decimal("0.00"),
                total_amount=payable_amount,
                address_snapshot=None,
                shipping_snapshot={"mode": "face_meetup", "freight_amount": "0.00"},
                buyer_level_id=level_id,
                buyer_level_snapshot={
                    "level_id": str(level_id) if level_id else None,
                    "level_name": level_name,
                    "discount_factor": str(discount_factor),
                },
                commission_policy_id=None,
                commission_result_snapshot=None,
                pricing_version="ckcoral-direct-v1",
                expires_at=now + timedelta(days=3650),
                acceptance_status="pending",
                admin_remark="",
                revision=1,
            )
            self.session.add(order)
            await self.session.flush()

            # 原子预占对应数量库存
            await InventoryService.for_session(self.session).reserve(order_id, {sku.id: quantity})

            # 原子扣减积分并写入不可变积分账本
            if points_used > 0:
                points_account.available_points -= points_used
                points_account.revision += 1
                self.session.add(
                    PointsLedger(
                        id=new_uuid7(),
                        account_id=points_account.id,
                        entry_type="spend",
                        available_delta=-points_used,
                        frozen_delta=0,
                        debt_delta=0,
                        source_type="order",
                        source_id=order_id,
                        rule_code="direct_buy_deduct",
                        order_id=order_id,
                        balance_after=points_account.available_points,
                        operator_id=None,
                        idempotency_key=f"direct-buy-points:{order_id}",
                        note=f"直购下单自动抵扣积分（单号 {order_no}）",
                    )
                )

            item = OrderItem(
                id=new_uuid7(),
                order_id=order_id,
                product_id=product.id,
                sku_id=sku.id,
                product_name=product.name,
                goods_sn=product.sn or sku.code,
                goods_image_url=cover_url,
                sku_code=sku.code,
                points_earn_ratio_snapshot=category.points_earn_ratio,
                specifications=sku.specifications,
                quantity=quantity,
                unit_price=unit_discounted,
                line_amount=discounted_amount,
                price_snapshot={
                    "unit_original_price": str(unit_original),
                    "unit_discounted_price": str(unit_discounted),
                    "quantity": quantity,
                    "original_price": str(original_amount),
                    "discount_factor": str(discount_factor),
                    "discounted_price": str(discounted_amount),
                    "points_used": points_used,
                },
                commission_snapshot={"disabled": True, "reason": "direct_meetup"},
                category_snapshot={
                    "category_id": str(category.id),
                    "category_name": category.name,
                    "points_earn_ratio": str(category.points_earn_ratio),
                    "purchase_mode": purchase_mode,
                },
                brand_snapshot=None,
                weight_grams=sku.weight_grams,
                product_revision=product.revision,
            )
            self.session.add(item)
            self.session.add(
                OrderEvent(
                    id=new_uuid7(),
                    order_id=order_id,
                    revision=1,
                    from_status=None,
                    to_status="pending_meetup",
                    event_type="direct_order_created",
                    actor_type="user",
                    actor_id=user_id,
                    operation_source="customer",
                    batch_id=None,
                    reason=(
                        "会员确认单件直购下单"
                        if purchase_mode == "single_direct"
                        else f"会员确认正常物品直购下单（数量 {quantity} 件）"
                    ),
                )
            )

            # 仅单件直购商品下单后立即下架；正常物品保持在售态（库存归 0 时前端继续展示并禁用购买）
            if purchase_mode == "single_direct":
                product.status = "off_sale"
                product.revision += 1
            await self.session.flush()
            await self.session.refresh(order)
            return await self._to_order_read(order)

    async def my_direct_orders(
        self, *, user_id: UUID, page: int, page_size: int, status: DirectOrderStatus | None = None
    ) -> PageResult[DirectOrderRead]:
        filters = [Order.user_id == user_id, Order.order_mode == "direct_meetup"]
        if status is not None:
            filters.append(Order.status == status)
        total = int((await self.session.scalar(select(func.count()).select_from(Order).where(*filters))) or 0)
        rows = list(
            (
                await self.session.scalars(
                    select(Order)
                    .where(*filters)
                    .order_by(Order.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        items = [await self._to_order_read(row) for row in rows]
        return PageResult.create(items=items, total=total, page=page, page_size=page_size)

    async def my_direct_order_detail(self, *, user_id: UUID, order_id: UUID) -> DirectOrderDetailRead:
        order = (
            await self.session.scalars(
                select(Order).where(Order.id == order_id, Order.user_id == user_id, Order.order_mode == "direct_meetup")
            )
        ).one_or_none()
        if order is None:
            raise AppException(status_code=404, code=ErrorCode.ORDER_NOT_FOUND, message="订单不存在")
        base = await self._to_order_read(order)
        events = list(
            (
                await self.session.scalars(
                    select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)
                )
            ).all()
        )
        return DirectOrderDetailRead(
            **base.model_dump(),
            events=[
                DirectOrderEventRead(
                    id=ev.id,
                    revision=ev.revision,
                    from_status=ev.from_status,
                    to_status=ev.to_status,
                    event_type=ev.event_type,
                    actor_type=ev.actor_type,
                    actor_id=ev.actor_id,
                    operation_source=ev.operation_source,
                    batch_id=ev.batch_id,
                    reason=ev.reason,
                    created_at=ev.created_at,
                )
                for ev in events
            ],
        )

    async def update_product_direct_meta(
        self, product_id: UUID, payload: DirectProductMetaUpdateIn
    ) -> DirectProductDetailRead:
        async def _op() -> DirectProductDetailRead:
            product = (
                await self.session.scalars(select(Product).where(Product.id == product_id).with_for_update())
            ).one_or_none()
            if product is None:
                raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
            if product.revision != payload.revision:
                raise AppException(
                    status_code=409, code=ErrorCode.PRODUCT_REVISION_CONFLICT, message="商品版本已变更，请刷新"
                )
            if payload.video_asset_id is not None:
                video = (
                    await self.session.scalars(
                        select(Asset).where(Asset.id == payload.video_asset_id).with_for_update()
                    )
                ).one_or_none()
                if video is None:
                    raise AppException(status_code=404, code=ErrorCode.ASSET_NOT_FOUND, message="视频资产不存在")
                if video.scene != UploadScene.PRODUCT_VIDEO.value:
                    raise AppException(
                        status_code=422,
                        code=ErrorCode.ASSET_TYPE_NOT_ALLOWED,
                        message="仅允许绑定 product_video 场景的视频资产",
                    )
            unique_extra = list(dict.fromkeys(cid for cid in payload.extra_category_ids if cid != product.category_id))
            if unique_extra:
                found = set(
                    (await self.session.scalars(select(Category.id).where(Category.id.in_(unique_extra)))).all()
                )
                if len(found) != len(unique_extra):
                    raise AppException(status_code=404, code=ErrorCode.CATEGORY_NOT_FOUND, message="部分扩展分类不存在")

            product.sn = payload.sn
            product.video_asset_id = payload.video_asset_id
            product.sale_mode = payload.sale_mode
            product.is_batch_sealed = payload.is_batch_sealed
            product.batch_code = payload.batch_code
            if payload.is_batch_sealed and product.status == "on_sale":
                product.status = "off_sale"
            product.revision += 1

            old_extras = list(
                (
                    await self.session.scalars(
                        select(ProductExtraCategory).where(ProductExtraCategory.product_id == product.id)
                    )
                ).all()
            )
            for row in old_extras:
                await self.session.delete(row)
            await self.session.flush()
            for cid in unique_extra:
                self.session.add(ProductExtraCategory(product_id=product.id, category_id=cid))
            await self.session.flush()
            return await self.public_product_detail(product.id)

        return await self._admin_write(
            action="product.direct_meta.update",
            permission=PermissionCode.PRODUCTS_UPDATE,
            target_type="product",
            target_id=product_id,
            changed_fields={
                "sn": payload.sn,
                "has_video": payload.video_asset_id is not None,
                "is_batch_sealed": payload.is_batch_sealed,
                "batch_code": payload.batch_code,
            },
            operation=_op,
        )

    async def update_category_points_ratio(
        self, category_id: UUID, payload: CategoryPointsRatioUpdateIn
    ) -> CategoryPointsRatioRead:
        async def _op() -> CategoryPointsRatioRead:
            cat = (
                await self.session.scalars(select(Category).where(Category.id == category_id).with_for_update())
            ).one_or_none()
            if cat is None:
                raise AppException(status_code=404, code=ErrorCode.CATEGORY_NOT_FOUND, message="分类不存在")
            if cat.revision != payload.revision:
                raise AppException(status_code=409, code=ErrorCode.CATEGORY_REVISION_CONFLICT, message="分类版本已变更")
            cat.slug = payload.slug
            cat.points_earn_ratio = payload.points_earn_ratio
            cat.revision += 1
            await self.session.flush()
            return CategoryPointsRatioRead(
                id=cat.id,
                name=cat.name,
                slug=cat.slug,
                points_earn_ratio=cat.points_earn_ratio,
                revision=cat.revision,
            )

        return await self._admin_write(
            action="category.points_ratio.update",
            permission=PermissionCode.PRODUCT_CATEGORIES_UPDATE,
            target_type="product_category",
            target_id=category_id,
            changed_fields={"points_earn_ratio": str(payload.points_earn_ratio), "slug": payload.slug},
            operation=_op,
        )

    async def seal_batch(self, payload: BatchSealIn) -> BatchSealOut:
        async def _op() -> BatchSealOut:
            # 一键封存旧批仅作用于“单件直购”分类货品，避免误封存正常物品
            single_cat_ids = select(Category.id).where(Category.purchase_mode == "single_direct")
            filters = [
                Product.sale_mode == "direct_meetup",
                Product.is_batch_sealed.is_(False),
                Product.category_id.in_(single_cat_ids),
            ]
            if payload.batch_code:
                filters.append(Product.batch_code == payload.batch_code)
            rows = list(
                (
                    await self.session.scalars(select(Product).where(*filters).order_by(Product.id).with_for_update())
                ).all()
            )
            for item in rows:
                item.is_batch_sealed = True
                if item.status == "on_sale":
                    item.status = "off_sale"
                item.revision += 1
            await self.session.flush()
            return BatchSealOut(sealed_count=len(rows))

        return await self._admin_write(
            action="product.direct.seal_batch",
            permission=PermissionCode.PRODUCTS_BATCH_SEAL,
            target_type="product",
            target_id=None,
            changed_fields={"batch_code": payload.batch_code},
            operation=_op,
        )

    async def _classify_direct_products(
        self, *, batch_code: str | None = None, lock: bool = False
    ) -> tuple[list[Product], int, int, int, int, int]:
        # 批次开售预览与一键上架仅统计和操作“单件直购”分类货品
        single_cat_ids = select(Category.id).where(Category.purchase_mode == "single_direct")
        filters = [Product.sale_mode == "direct_meetup", Product.category_id.in_(single_cat_ids)]
        if batch_code:
            filters.append(Product.batch_code == batch_code)
        stmt = select(Product).where(*filters).order_by(Product.id)
        if lock:
            stmt = stmt.with_for_update()
        products = list((await self.session.scalars(stmt)).all())
        if not products:
            return [], 0, 0, 0, 0, 0

        product_ids = [p.id for p in products]
        skus = list(
            (
                await self.session.scalars(
                    select(ProductSku)
                    .where(ProductSku.product_id.in_(product_ids), ProductSku.archived_at.is_(None))
                    .order_by(ProductSku.sku_no, ProductSku.id)
                )
            ).all()
        )
        primary_sku: dict[UUID, ProductSku] = {}
        for sku in skus:
            primary_sku.setdefault(sku.product_id, sku)
        sku_ids = [s.id for s in primary_sku.values()]
        inv_map = (
            {
                inv.sku_id: inv
                for inv in (
                    await self.session.scalars(select(InventoryAccount).where(InventoryAccount.sku_id.in_(sku_ids)))
                ).all()
            }
            if sku_ids
            else {}
        )

        eligible: list[Product] = []
        already_on_sale = 0
        sealed = 0
        reserved = 0
        sold_out = 0
        no_stock = 0

        for item in products:
            if item.is_sold_out:
                sold_out += 1
                continue
            if item.is_batch_sealed:
                sealed += 1
                continue
            item_sku = primary_sku.get(item.id)
            inv = inv_map.get(item_sku.id) if item_sku else None
            if inv is not None and inv.reserved > 0:
                reserved += 1
                continue
            if item_sku is None or not item_sku.is_active or inv is None or inv.available <= 0:
                no_stock += 1
                continue
            if item.status == "on_sale":
                already_on_sale += 1
                continue
            eligible.append(item)

        return eligible, already_on_sale, sealed, reserved, sold_out, no_stock

    async def open_sale_preview(self, *, batch_code: str | None = None) -> OpenSalePreviewRead:
        eligible, already_on_sale, sealed, reserved, sold_out, no_stock = await self._classify_direct_products(
            batch_code=batch_code, lock=False
        )
        return OpenSalePreviewRead(
            eligible_count=len(eligible),
            already_on_sale_count=already_on_sale,
            skipped_sealed_count=sealed,
            skipped_reserved_count=reserved,
            skipped_sold_out_count=sold_out,
            skipped_no_stock_count=no_stock,
        )

    async def open_sale(self, payload: OpenSaleExecuteIn) -> OpenSaleExecuteOut:
        async def _op() -> OpenSaleExecuteOut:
            eligible, _, sealed, reserved, sold_out, _ = await self._classify_direct_products(
                batch_code=payload.batch_code, lock=True
            )
            for item in eligible:
                item.status = "on_sale"
                item.revision += 1
            await self.session.flush()
            return OpenSaleExecuteOut(
                published_count=len(eligible),
                skipped_sealed_count=sealed,
                skipped_reserved_count=reserved,
                skipped_sold_out_count=sold_out,
            )

        return await self._admin_write(
            action="product.direct.open_sale",
            permission=PermissionCode.PRODUCTS_BATCH_SEAL,
            target_type="product",
            target_id=None,
            changed_fields={"batch_code": payload.batch_code},
            operation=_op,
        )

    async def complete_order_in_open_transaction(
        self,
        order_id: UUID,
        *,
        admin_id: UUID,
        operation_source: OperationSource,
        batch_id: UUID | None = None,
        reason: str = "",
    ) -> DirectOrderBatchItemResult:
        """单笔、批量勾选、Excel 回导三大入口唯一共用的当面成交核心引擎。"""
        order = (
            await self.session.scalars(
                select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
            )
        ).one_or_none()
        if order is None or order.order_mode != "direct_meetup":
            return DirectOrderBatchItemResult(
                order_id=order_id, order_no=None, outcome="failed", new_status=None, message="直购订单不存在"
            )
        if order.status != "pending_meetup":
            return DirectOrderBatchItemResult(
                order_id=order.id,
                order_no=order.order_no,
                outcome="skipped",
                new_status=order.status,
                message=f"订单当前状态为 {order.status}，非待交易单已跳过",
            )

        items = list(
            (
                await self.session.scalars(
                    select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)
                )
            ).all()
        )
        if not items:
            return DirectOrderBatchItemResult(
                order_id=order.id,
                order_no=order.order_no,
                outcome="failed",
                new_status=order.status,
                message="订单缺少商品明细",
            )

        primary_item = items[0]
        now = datetime.now(UTC)

        # 1. 确认库存预占；仅单件直购货品成交后标记永久已售并下架，正常物品不改动在售态
        quantities = {item.sku_id: item.quantity for item in items}
        await InventoryService.for_session(self.session).transition_reservations(
            order.id, quantities, "confirmed", archived_sku_ids=set()
        )
        item_purchase_mode = str(primary_item.category_snapshot.get("purchase_mode") or "single_direct")
        if item_purchase_mode == "single_direct":
            product = (
                await self.session.scalars(
                    select(Product).where(Product.id == primary_item.product_id).with_for_update()
                )
            ).one_or_none()
            if product is not None:
                product.is_sold_out = True
                product.status = "off_sale"
                product.revision += 1

        # 2. 更新订单状态与经办人
        order.status = "completed"
        order.completed_at = now
        order.completed_by_id = admin_id
        order.revision += 1
        self.session.add(
            OrderEvent(
                id=new_uuid7(),
                order_id=order.id,
                revision=order.revision,
                from_status="pending_meetup",
                to_status="completed",
                event_type="direct_order_completed",
                actor_type="admin",
                actor_id=admin_id,
                operation_source=operation_source,
                batch_id=batch_id,
                reason=reason.strip() or "运营确认线下当面交收完成",
            )
        )

        # 3. 成交赠分（仅正交易额按冻结分类比率取整发放，零额单绝不发默认分）
        earned_points = 0
        if order.total_amount > Decimal("0") and primary_item.points_earn_ratio_snapshot > Decimal("0"):
            earned_points = int(Decimal(int(order.total_amount)) * primary_item.points_earn_ratio_snapshot)
        if earned_points > 0:
            points_account = (
                await self.session.scalars(
                    select(PointsAccount).where(PointsAccount.user_id == order.user_id).with_for_update()
                )
            ).one_or_none()
            if points_account is None:
                await CustomerAccountsService(self.session).initialize_in_open_transaction(order.user_id)
                points_account = (
                    await self.session.scalars(
                        select(PointsAccount).where(PointsAccount.user_id == order.user_id).with_for_update()
                    )
                ).one()
            points_account.available_points += earned_points
            points_account.revision += 1
            self.session.add(
                PointsLedger(
                    id=new_uuid7(),
                    account_id=points_account.id,
                    entry_type="grant",
                    available_delta=earned_points,
                    frozen_delta=0,
                    debt_delta=0,
                    source_type="order",
                    source_id=order.id,
                    rule_code="direct_complete_earn",
                    order_id=order.id,
                    balance_after=points_account.available_points,
                    operator_id=admin_id,
                    idempotency_key=f"direct-complete-points:{order.id}",
                    note=f"直购成交赠分（单号 {order.order_no or order.id}）",
                )
            )

        # 4. 记录直购成交购买数量与累计消费额，触发会员等级自动评估升级
        membership_service = MembershipService(session=self.session)
        total_quantity = sum(item.quantity for item in items)
        if total_quantity > 0:
            await membership_service.record_qualification_event(
                user_id=order.user_id,
                metric="purchase_count",
                source_type="order_confirm",
                source_id=order.id,
                order_id=order.id,
                idempotency_key=f"direct-order-purchase-count:{order.id}",
                count_delta=total_quantity,
                trigger_type="order",
                occurred_at=now,
            )
        if order.total_amount > Decimal("0"):
            await membership_service.record_qualification_event(
                user_id=order.user_id,
                metric="consumption",
                source_type="order_confirm",
                source_id=order.id,
                order_id=order.id,
                idempotency_key=f"direct-order-consumption:{order.id}",
                amount_delta=order.total_amount,
                trigger_type="order",
                occurred_at=now,
            )

        await self.session.flush()
        return DirectOrderBatchItemResult(
            order_id=order.id,
            order_no=order.order_no,
            outcome="succeeded",
            new_status="completed",
            points_changed=earned_points,
            message=f"当面成交确认成功，赠分 {earned_points}",
        )

    async def cancel_order_in_open_transaction(
        self,
        order_id: UUID,
        *,
        admin_id: UUID,
        operation_source: OperationSource,
        batch_id: UUID | None = None,
        reason: str = "",
    ) -> DirectOrderBatchItemResult:
        """单笔、批量勾选、Excel 回导三大入口唯一共用的客服取消核心引擎。"""
        order = (
            await self.session.scalars(
                select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
            )
        ).one_or_none()
        if order is None or order.order_mode != "direct_meetup":
            return DirectOrderBatchItemResult(
                order_id=order_id, order_no=None, outcome="failed", new_status=None, message="直购订单不存在"
            )
        if order.status != "pending_meetup":
            return DirectOrderBatchItemResult(
                order_id=order.id,
                order_no=order.order_no,
                outcome="skipped",
                new_status=order.status,
                message=f"订单当前状态为 {order.status}，仅待交易单允许取消",
            )

        items = list(
            (
                await self.session.scalars(
                    select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)
                )
            ).all()
        )
        now = datetime.now(UTC)
        cancel_reason = reason.strip() or "客服受理取消直购订单"

        # 1. 释放库存预占；单件直购按封存锁决定是否恢复上架，正常物品仅归还库存不篡改上下架态
        if items:
            quantities = {item.sku_id: item.quantity for item in items}
            await InventoryService.for_session(self.session).transition_reservations(
                order.id, quantities, "released", archived_sku_ids=set()
            )
            item_purchase_mode = str(items[0].category_snapshot.get("purchase_mode") or "single_direct")
            if item_purchase_mode == "single_direct":
                product = (
                    await self.session.scalars(
                        select(Product).where(Product.id == items[0].product_id).with_for_update()
                    )
                ).one_or_none()
                if product is not None:
                    if not product.is_batch_sealed and not product.is_sold_out:
                        product.status = "on_sale"
                    else:
                        product.status = "off_sale"
                    product.revision += 1

        # 2. 按原单实际抵扣数幂等返还积分
        refunded_points = 0
        if order.points_used > 0:
            points_account = (
                await self.session.scalars(
                    select(PointsAccount).where(PointsAccount.user_id == order.user_id).with_for_update()
                )
            ).one()
            points_account.available_points += order.points_used
            points_account.revision += 1
            refunded_points = order.points_used
            self.session.add(
                PointsLedger(
                    id=new_uuid7(),
                    account_id=points_account.id,
                    entry_type="release",
                    available_delta=order.points_used,
                    frozen_delta=0,
                    debt_delta=0,
                    source_type="refund",
                    source_id=order.id,
                    rule_code="direct_cancel_refund",
                    order_id=order.id,
                    balance_after=points_account.available_points,
                    operator_id=admin_id,
                    idempotency_key=f"direct-cancel-points:{order.id}",
                    note=f"取消直购订单退还抵扣积分（单号 {order.order_no or order.id}）",
                )
            )

        # 3. 更新订单状态与日志
        order.status = "cancelled"
        order.cancelled_at = now
        order.cancelled_by_id = admin_id
        order.cancel_reason = cancel_reason
        order.revision += 1
        self.session.add(
            OrderEvent(
                id=new_uuid7(),
                order_id=order.id,
                revision=order.revision,
                from_status="pending_meetup",
                to_status="cancelled",
                event_type="direct_order_cancelled",
                actor_type="admin",
                actor_id=admin_id,
                operation_source=operation_source,
                batch_id=batch_id,
                reason=cancel_reason,
            )
        )
        await self.session.flush()
        return DirectOrderBatchItemResult(
            order_id=order.id,
            order_no=order.order_no,
            outcome="succeeded",
            new_status="cancelled",
            points_changed=refunded_points,
            message=f"已取消订单，退还积分 {refunded_points}",
        )

    async def admin_complete_single(self, order_id: UUID, payload: DirectOrderActionIn) -> DirectOrderBatchItemResult:
        if self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        actor_id = self.actor_id

        async def _op() -> DirectOrderBatchItemResult:
            result = await self.complete_order_in_open_transaction(
                order_id, admin_id=actor_id, operation_source="single", reason=payload.reason
            )
            if result.outcome != "succeeded":
                raise AppException(status_code=409, code=ErrorCode.ORDER_STATE_CONFLICT, message=result.message)
            return result

        return await self._admin_write(
            action="order.direct.complete",
            permission=PermissionCode.ORDERS_DIRECT_COMPLETE,
            target_type="order",
            target_id=order_id,
            changed_fields={"reason": payload.reason},
            operation=_op,
        )

    async def admin_complete_batch(self, payload: DirectOrderBatchActionIn) -> DirectOrderBatchResult:
        if self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        actor_id = self.actor_id
        batch_id = new_uuid7()

        async def _op() -> DirectOrderBatchResult:
            results: list[DirectOrderBatchItemResult] = []
            for oid in sorted(payload.order_ids):
                results.append(
                    await self.complete_order_in_open_transaction(
                        oid,
                        admin_id=actor_id,
                        operation_source="batch",
                        batch_id=batch_id,
                        reason=payload.reason,
                    )
                )
            return DirectOrderBatchResult(
                batch_id=batch_id,
                succeeded_count=sum(1 for r in results if r.outcome == "succeeded"),
                skipped_count=sum(1 for r in results if r.outcome == "skipped"),
                failed_count=sum(1 for r in results if r.outcome == "failed"),
                results=results,
            )

        return await self._admin_write(
            action="order.direct.complete.batch",
            permission=PermissionCode.ORDERS_DIRECT_COMPLETE,
            target_type="order",
            target_id=None,
            changed_fields={"batch_id": str(batch_id), "count": len(payload.order_ids)},
            operation=_op,
        )

    async def admin_cancel_single(self, order_id: UUID, payload: DirectOrderActionIn) -> DirectOrderBatchItemResult:
        if self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        actor_id = self.actor_id

        async def _op() -> DirectOrderBatchItemResult:
            result = await self.cancel_order_in_open_transaction(
                order_id, admin_id=actor_id, operation_source="single", reason=payload.reason
            )
            if result.outcome != "succeeded":
                raise AppException(status_code=409, code=ErrorCode.ORDER_STATE_CONFLICT, message=result.message)
            return result

        return await self._admin_write(
            action="order.direct.cancel",
            permission=PermissionCode.ORDERS_DIRECT_CANCEL,
            target_type="order",
            target_id=order_id,
            changed_fields={"reason": payload.reason},
            operation=_op,
        )

    async def admin_cancel_batch(self, payload: DirectOrderBatchActionIn) -> DirectOrderBatchResult:
        if self.actor_id is None:
            raise AppException(status_code=403, code=ErrorCode.PERMISSION_DENIED, message="需要管理员权限")
        actor_id = self.actor_id
        batch_id = new_uuid7()

        async def _op() -> DirectOrderBatchResult:
            results: list[DirectOrderBatchItemResult] = []
            for oid in sorted(payload.order_ids):
                results.append(
                    await self.cancel_order_in_open_transaction(
                        oid,
                        admin_id=actor_id,
                        operation_source="batch",
                        batch_id=batch_id,
                        reason=payload.reason,
                    )
                )
            return DirectOrderBatchResult(
                batch_id=batch_id,
                succeeded_count=sum(1 for r in results if r.outcome == "succeeded"),
                skipped_count=sum(1 for r in results if r.outcome == "skipped"),
                failed_count=sum(1 for r in results if r.outcome == "failed"),
                results=results,
            )

        return await self._admin_write(
            action="order.direct.cancel.batch",
            permission=PermissionCode.ORDERS_DIRECT_CANCEL,
            target_type="order",
            target_id=None,
            changed_fields={"batch_id": str(batch_id), "count": len(payload.order_ids)},
            operation=_op,
        )

    async def admin_update_remark(self, order_id: UUID, payload: DirectOrderRemarkIn) -> DirectOrderRead:
        async def _op() -> DirectOrderRead:
            order = (
                await self.session.scalars(
                    select(Order).where(Order.id == order_id, Order.order_mode == "direct_meetup").with_for_update()
                )
            ).one_or_none()
            if order is None:
                raise AppException(status_code=404, code=ErrorCode.ORDER_NOT_FOUND, message="直购订单不存在")
            if order.revision != payload.revision:
                raise AppException(
                    status_code=409, code=ErrorCode.ORDER_STATE_CONFLICT, message="订单版本已变更，请刷新"
                )
            order.admin_remark = payload.admin_remark.strip()
            order.revision += 1
            await self.session.flush()
            return await self._to_order_read(order)

        return await self._admin_write(
            action="order.direct.remark",
            permission=PermissionCode.ORDERS_REMARK,
            target_type="order",
            target_id=order_id,
            changed_fields={"remark_length": len(payload.admin_remark.strip())},
            operation=_op,
        )

    def _build_admin_order_filters(self, filters: AdminDirectOrderFilters) -> list[object]:
        conditions: list[object] = [Order.order_mode == "direct_meetup"]
        if filters.status is not None:
            conditions.append(Order.status == filters.status)
        if filters.start_date is not None and filters.end_date is not None and filters.end_date < filters.start_date:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="结束日期不能早于开始日期")
        tz = timezone(timedelta(minutes=filters.tz_offset_minutes))
        if filters.start_date is not None:
            start_dt = datetime.combine(filters.start_date, time.min, tzinfo=tz).astimezone(UTC)
            conditions.append(Order.created_at >= start_dt)
            effective_end_date = filters.end_date or filters.start_date
            end_dt = datetime.combine(effective_end_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
            conditions.append(Order.created_at < end_dt)
        elif filters.end_date is not None:
            end_dt = datetime.combine(filters.end_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
            conditions.append(Order.created_at < end_dt)
        if filters.keyword:
            pattern = f"%{filters.keyword.strip()}%"
            user_sub = select(User.id).where(
                or_(User.username.ilike(pattern), User.phone_e164.ilike(pattern), User.display_name.ilike(pattern))
            )
            item_sub = select(OrderItem.order_id).where(
                or_(
                    OrderItem.goods_sn.ilike(pattern),
                    OrderItem.product_name.ilike(pattern),
                    OrderItem.sku_code.ilike(pattern),
                )
            )
            conditions.append(or_(Order.order_no.ilike(pattern), Order.user_id.in_(user_sub), Order.id.in_(item_sub)))
        return conditions

    async def admin_order_page(self, filters: AdminDirectOrderFilters) -> AdminDirectOrderPage:
        conditions = self._build_admin_order_filters(filters)
        all_matched = list(
            (await self.session.scalars(select(Order).where(*conditions).order_by(Order.id.desc()))).all()  # type: ignore[arg-type]
        )
        total = len(all_matched)
        start = (filters.page - 1) * filters.page_size
        page_rows = all_matched[start : start + filters.page_size]
        items = [await self._to_order_read(row) for row in page_rows]

        summary = DirectOrderSummaryRead(
            total_count=total,
            pending_meetup_count=sum(1 for row in all_matched if row.status == "pending_meetup"),
            completed_count=sum(1 for row in all_matched if row.status == "completed"),
            cancelled_count=sum(1 for row in all_matched if row.status == "cancelled"),
            original_amount_sum=sum(
                (
                    row.original_amount
                    if row.original_amount is not None
                    else row.items_amount + row.rank_discount_amount
                    for row in all_matched
                ),
                Decimal("0.00"),
            ),
            rank_discount_sum=sum((row.rank_discount_amount for row in all_matched), Decimal("0.00")),
            points_used_sum=sum(row.points_used for row in all_matched),
            payable_amount_sum=sum(
                (row.total_amount for row in all_matched if row.status == "pending_meetup"),
                Decimal("0.00"),
            ),
            completed_amount_sum=sum(
                (row.total_amount for row in all_matched if row.status == "completed"),
                Decimal("0.00"),
            ),
        )
        total_pages = (total + filters.page_size - 1) // filters.page_size if total else 0
        return AdminDirectOrderPage(
            items=items,
            page=filters.page,
            page_size=filters.page_size,
            total=total,
            total_pages=total_pages,
            summary=summary,
        )

    async def admin_order_detail(self, order_id: UUID) -> DirectOrderDetailRead:
        order = (
            await self.session.scalars(select(Order).where(Order.id == order_id, Order.order_mode == "direct_meetup"))
        ).one_or_none()
        if order is None:
            raise AppException(status_code=404, code=ErrorCode.ORDER_NOT_FOUND, message="直购订单不存在")
        base = await self._to_order_read(order)
        events = list(
            (
                await self.session.scalars(
                    select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)
                )
            ).all()
        )
        return DirectOrderDetailRead(
            **base.model_dump(),
            events=[
                DirectOrderEventRead(
                    id=ev.id,
                    revision=ev.revision,
                    from_status=ev.from_status,
                    to_status=ev.to_status,
                    event_type=ev.event_type,
                    actor_type=ev.actor_type,
                    actor_id=ev.actor_id,
                    operation_source=ev.operation_source,
                    batch_id=ev.batch_id,
                    reason=ev.reason,
                    created_at=ev.created_at,
                )
                for ev in events
            ],
        )


__all__ = ["DirectCommerceService"]
