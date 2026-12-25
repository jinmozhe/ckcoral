"""CK Coral 阶段 3 会员互动、积分规则、人工调分与公开反馈板应用服务。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, TypeVar, cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.batch import BatchCompleted
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.db.models.asset import Asset
from app.db.models.ckcoral_ops import CustomerFeedback, PointsRule
from app.db.models.distribution import MemberLevel, MemberLevelCondition, MemberProfile, PointsAccount, PointsLedger
from app.db.models.identity import User
from app.db.models.order import Order, OrderItem
from app.db.transaction import transaction_scope
from app.domains.admin.permissions import PermissionCode
from app.domains.assets.schemas import UploaderType, UploadScene
from app.services.admin_audit import AdminAuditCoordinator
from app.services.customer_accounts import CustomerAccountsService
from app.services.direct_commerce_schemas import DirectOrderRead, DirectOrderStatus
from app.services.member_engagement_schemas import (
    AdminFeedbackRead,
    FeedbackBatchDeleteIn,
    FeedbackBatchVisibilityIn,
    FeedbackCreateIn,
    FeedbackEligibilityRead,
    FeedbackImageRead,
    FeedbackReplyIn,
    ManualPointsAdjustIn,
    ManualPointsAdjustOut,
    MemberDirectSummaryRead,
    MemberPointsLedgerRead,
    PointsRuleCreateIn,
    PointsRuleDirection,
    PointsRuleRead,
    PointsRuleUpdateIn,
    PublicFeedbackRead,
)

T = TypeVar("T")

_RULE_CODE_LABELS: dict[str, str] = {
    "register": "新會員註冊贈分",
    "direct_deduct": "直購下單積分抵扣",
    "direct_complete": "直購當面成交贈分",
    "direct_cancel_refund": "取消訂單返還抵扣積分",
    "manual_add": "客服人工增發積分",
    "manual_reduce": "客服人工扣減積分",
    "legacy_opening": "歷史積分結餘遷入",
}


def _resolve_rule_label(rule_code: str | None, source_type: str, entry_type: str, rule_names: dict[str, str]) -> str:
    if rule_code and rule_code in rule_names:
        return rule_names[rule_code]
    if rule_code and rule_code in _RULE_CODE_LABELS:
        return _RULE_CODE_LABELS[rule_code]
    fallback = {
        ("register", "grant"): "會員註冊獎勵",
        ("order", "spend"): "訂單積分抵扣",
        ("order", "grant"): "訂單成交贈分",
        ("refund", "release"): "訂單取消返還積分",
        ("manual", "grant"): "人工發放積分",
        ("manual", "reverse"): "人工扣減積分",
    }
    return fallback.get((source_type, entry_type), "積分變動")


class MemberEngagementService:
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

    async def _serialize_direct_orders(self, orders: list[Order]) -> list[DirectOrderRead]:
        if not orders:
            return []
        order_ids = [item.id for item in orders]
        user_ids = list({item.user_id for item in orders})
        users_by_id = {
            user.id: user for user in (await self.session.scalars(select(User).where(User.id.in_(user_ids)))).all()
        }
        items = list(
            (
                await self.session.scalars(
                    select(OrderItem).where(OrderItem.order_id.in_(order_ids)).order_by(OrderItem.id)
                )
            ).all()
        )
        first_item_by_order: dict[UUID, OrderItem] = {}
        for item in items:
            first_item_by_order.setdefault(item.order_id, item)
        results: list[DirectOrderRead] = []
        for order in orders:
            user = users_by_id.get(order.user_id)
            first_item = first_item_by_order.get(order.id)
            level_name = cast(str | None, order.buyer_level_snapshot.get("level_name"))
            original = (
                order.original_amount
                if order.original_amount is not None
                else order.items_amount + order.rank_discount_amount
            )
            raw_mode = first_item.category_snapshot.get("purchase_mode") if first_item else None
            order_purchase_mode: Literal["single_direct", "normal_goods"] = (
                "normal_goods" if raw_mode == "normal_goods" else "single_direct"
            )
            results.append(
                DirectOrderRead(
                    id=order.id,
                    order_no=order.order_no,
                    user_id=order.user_id,
                    username=user.username if user else "",
                    phone_masked=user.phone_masked if user else None,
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
                    product_id=first_item.product_id if first_item else None,
                    goods_sn=(first_item.goods_sn or first_item.sku_code) if first_item else None,
                    product_name=first_item.product_name if first_item else None,
                    goods_image_url=first_item.goods_image_url if first_item else None,
                    purchase_mode=order_purchase_mode,
                    quantity=first_item.quantity if first_item else 1,
                    unit_price=first_item.unit_price if first_item else order.items_amount,
                    points_earn_ratio=first_item.points_earn_ratio_snapshot if first_item else Decimal("0.0000"),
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
            )
        return results

    async def member_direct_summary(self, *, user_id: UUID) -> MemberDirectSummaryRead:
        user = (await self.session.scalars(select(User).where(User.id == user_id))).one_or_none()
        if user is None or user.deleted_at is not None:
            raise AppException(status_code=404, code=ErrorCode.USER_NOT_FOUND, message="会员账号不存在")

        profile = (
            await self.session.scalars(select(MemberProfile).where(MemberProfile.user_id == user_id))
        ).one_or_none()
        points_account = (
            await self.session.scalars(select(PointsAccount).where(PointsAccount.user_id == user_id))
        ).one_or_none()
        available_points = int(points_account.available_points) if points_account is not None else 0

        current_level: MemberLevel | None = None
        if profile is not None and profile.level_id is not None:
            current_level = (
                await self.session.scalars(select(MemberLevel).where(MemberLevel.id == profile.level_id))
            ).one_or_none()

        active_levels = list(
            (
                await self.session.scalars(
                    select(MemberLevel)
                    .where(MemberLevel.is_active.is_(True))
                    .order_by(MemberLevel.level_rank.asc(), MemberLevel.id.asc())
                )
            ).all()
        )
        current_rank = current_level.level_rank if current_level is not None else 0
        next_level = next((lvl for lvl in active_levels if lvl.level_rank > current_rank), None)
        next_threshold: Decimal | None = None
        if next_level is not None:
            condition = (
                await self.session.scalars(
                    select(MemberLevelCondition).where(
                        MemberLevelCondition.level_id == next_level.id,
                        MemberLevelCondition.metric == "consumption",
                        MemberLevelCondition.aggregation == "cumulative",
                        MemberLevelCondition.is_active.is_(True),
                    )
                )
            ).one_or_none()
            if condition is not None and condition.amount_threshold is not None:
                next_threshold = condition.amount_threshold

        completed_row = (
            await self.session.execute(
                select(
                    func.count(Order.id),
                    func.coalesce(func.sum(Order.total_amount), Decimal("0.00")),
                ).where(
                    Order.user_id == user_id,
                    Order.order_mode == "direct_meetup",
                    Order.status == "completed",
                )
            )
        ).one()
        completed_count = int(completed_row[0] or 0)
        completed_amount = Decimal(completed_row[1] or Decimal("0.00"))

        amount_to_next: Decimal | None = None
        if next_threshold is not None:
            gap = next_threshold - completed_amount
            amount_to_next = gap if gap > Decimal("0.00") else Decimal("0.00")

        pending_row = (
            await self.session.execute(
                select(
                    func.count(Order.id),
                    func.coalesce(
                        func.sum(func.coalesce(Order.original_amount, Order.items_amount + Order.rank_discount_amount)),
                        Decimal("0.00"),
                    ),
                    func.coalesce(func.sum(Order.rank_discount_amount), Decimal("0.00")),
                    func.coalesce(func.sum(Order.points_used), 0),
                    func.coalesce(func.sum(Order.total_amount), Decimal("0.00")),
                ).where(
                    Order.user_id == user_id,
                    Order.order_mode == "direct_meetup",
                    Order.status == "pending_meetup",
                )
            )
        ).one()

        recent_pending = list(
            (
                await self.session.scalars(
                    select(Order)
                    .where(
                        Order.user_id == user_id,
                        Order.order_mode == "direct_meetup",
                        Order.status == "pending_meetup",
                    )
                    .order_by(Order.id.desc())
                    .limit(10)
                )
            ).all()
        )

        return MemberDirectSummaryRead(
            user_id=user.id,
            username=user.username,
            display_name=user.display_name,
            phone_e164=user.phone_e164,
            available_points=available_points,
            level_code=current_level.code if current_level else None,
            level_name=current_level.name if current_level else None,
            discount_factor=current_level.discount_factor if current_level else Decimal("1.000000"),
            level_rank=current_level.level_rank if current_level else None,
            next_level_name=next_level.name if next_level else None,
            next_level_threshold=next_threshold,
            completed_direct_count=completed_count,
            completed_direct_amount=completed_amount,
            amount_to_next_level=amount_to_next,
            pending_order_count=int(pending_row[0] or 0),
            pending_original_amount=Decimal(pending_row[1] or Decimal("0.00")),
            pending_member_discount_amount=Decimal(pending_row[2] or Decimal("0.00")),
            pending_points_deducted=int(pending_row[3] or 0),
            pending_cash_payable_amount=Decimal(pending_row[4] or Decimal("0.00")),
            recent_pending_orders=await self._serialize_direct_orders(recent_pending),
        )

    async def member_points_ledgers(
        self, *, user_id: UUID, page: int, page_size: int
    ) -> PageResult[MemberPointsLedgerRead]:
        account = (
            await self.session.scalars(select(PointsAccount).where(PointsAccount.user_id == user_id))
        ).one_or_none()
        if account is None:
            return PageResult.create(items=[], total=0, page=page, page_size=page_size)

        total = int(
            (
                await self.session.scalar(
                    select(func.count()).select_from(PointsLedger).where(PointsLedger.account_id == account.id)
                )
            )
            or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(PointsLedger)
                    .where(PointsLedger.account_id == account.id)
                    .order_by(PointsLedger.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        order_ids = list({row.order_id for row in rows if row.order_id is not None})
        order_no_by_id: dict[UUID, str] = {}
        if order_ids:
            for order_id, order_no in (
                await self.session.execute(select(Order.id, Order.order_no).where(Order.id.in_(order_ids)))
            ).all():
                order_no_by_id[order_id] = order_no

        rule_codes = list({row.rule_code for row in rows if row.rule_code})
        rule_names: dict[str, str] = {}
        if rule_codes:
            for code, name in (
                await self.session.execute(
                    select(PointsRule.code, PointsRule.name).where(PointsRule.code.in_(rule_codes))
                )
            ).all():
                rule_names[code] = name

        items = [
            MemberPointsLedgerRead(
                id=row.id,
                entry_type=row.entry_type,
                available_delta=int(row.available_delta),
                source_type=row.source_type,
                rule_code=row.rule_code,
                rule_label=_resolve_rule_label(row.rule_code, row.source_type, row.entry_type, rule_names),
                order_id=row.order_id,
                order_no=order_no_by_id.get(row.order_id) if row.order_id else None,
                balance_after=int(row.balance_after) if row.balance_after is not None else None,
                created_at=row.created_at,
            )
            for row in rows
        ]
        return PageResult.create(items=items, total=total, page=page, page_size=page_size)

    async def list_points_rules(self, *, page: int, page_size: int) -> PageResult[PointsRuleRead]:
        total = int((await self.session.scalar(select(func.count()).select_from(PointsRule))) or 0)
        rows = list(
            (
                await self.session.scalars(
                    select(PointsRule).order_by(PointsRule.id.desc()).offset((page - 1) * page_size).limit(page_size)
                )
            ).all()
        )
        return PageResult.create(
            items=[PointsRuleRead.model_validate(item) for item in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def create_points_rule(self, payload: PointsRuleCreateIn) -> PointsRuleRead:
        async def operation() -> PointsRuleRead:
            existing = (
                await self.session.scalars(select(PointsRule).where(PointsRule.code == payload.code))
            ).one_or_none()
            if existing is not None:
                raise AppException(status_code=409, code=ErrorCode.STATE_CONFLICT, message="积分规则编码已存在")
            rule = PointsRule(
                id=new_uuid7(),
                code=payload.code,
                name=payload.name,
                direction=payload.direction,
                default_points=payload.default_points,
                is_active=payload.is_active,
                description=payload.description,
                revision=1,
            )
            self.session.add(rule)
            try:
                await self.session.flush()
            except IntegrityError as exc:
                raise AppException(
                    status_code=409, code=ErrorCode.STATE_CONFLICT, message="积分规则编码已存在"
                ) from exc
            return PointsRuleRead.model_validate(rule)

        return await self._admin_write(
            action="points_rule.create",
            permission=PermissionCode.POINTS_RULES_UPDATE,
            target_type="points_rule",
            target_id=None,
            changed_fields={
                "code": payload.code,
                "direction": payload.direction,
                "default_points": payload.default_points,
            },
            operation=operation,
        )

    async def update_points_rule(self, rule_id: UUID, payload: PointsRuleUpdateIn) -> PointsRuleRead:
        async def operation() -> PointsRuleRead:
            rule = (
                await self.session.scalars(
                    select(PointsRule)
                    .where(PointsRule.id == rule_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if rule is None:
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="积分规则不存在")
            if rule.revision != payload.revision:
                raise AppException(
                    status_code=409, code=ErrorCode.STATE_CONFLICT, message="积分规则已被其他管理员修改，请刷新后重试"
                )
            rule.name = payload.name
            rule.direction = payload.direction
            rule.default_points = payload.default_points
            rule.is_active = payload.is_active
            rule.description = payload.description
            rule.revision += 1
            await self.session.flush()
            return PointsRuleRead.model_validate(rule)

        return await self._admin_write(
            action="points_rule.update",
            permission=PermissionCode.POINTS_RULES_UPDATE,
            target_type="points_rule",
            target_id=rule_id,
            changed_fields={
                "name": payload.name,
                "direction": payload.direction,
                "default_points": payload.default_points,
                "is_active": payload.is_active,
            },
            operation=operation,
        )

    async def manual_adjust_points(self, payload: ManualPointsAdjustIn) -> ManualPointsAdjustOut:
        rule_code = payload.rule_code or ("manual_add" if payload.direction == "add" else "manual_reduce")
        idempotency_key = f"manual_points:{payload.user_id}:{payload.request_id}"

        async def operation() -> ManualPointsAdjustOut:
            existing_ledger = (
                await self.session.scalars(select(PointsLedger).where(PointsLedger.idempotency_key == idempotency_key))
            ).one_or_none()
            if existing_ledger is not None:
                return ManualPointsAdjustOut(
                    ledger_id=existing_ledger.id,
                    user_id=payload.user_id,
                    direction="add" if existing_ledger.available_delta > 0 else "reduce",
                    available_delta=int(existing_ledger.available_delta),
                    balance_after=int(existing_ledger.balance_after or 0),
                    rule_code=existing_ledger.rule_code or rule_code,
                    created_at=existing_ledger.created_at,
                )

            user = (
                await self.session.scalars(select(User).where(User.id == payload.user_id, User.deleted_at.is_(None)))
            ).one_or_none()
            if user is None:
                raise AppException(status_code=404, code=ErrorCode.USER_NOT_FOUND, message="目标会员不存在")

            await CustomerAccountsService(self.session).initialize_in_open_transaction(user.id)
            account = (
                await self.session.scalars(
                    select(PointsAccount)
                    .where(PointsAccount.user_id == user.id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one()

            if payload.direction == "reduce":
                if account.available_points < payload.points:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.STATE_CONFLICT,
                        message=f"可用积分不足（当前可用 {account.available_points}），不能扣减 {payload.points}",
                    )
                delta = -payload.points
                entry_type = "reverse"
            else:
                delta = payload.points
                entry_type = "grant"

            account.available_points += delta
            account.revision += 1
            ledger = PointsLedger(
                id=new_uuid7(),
                account_id=account.id,
                entry_type=entry_type,
                available_delta=delta,
                frozen_delta=0,
                debt_delta=0,
                source_type="manual",
                source_id=payload.request_id,
                rule_code=rule_code,
                balance_after=account.available_points,
                operator_id=self.actor_id,
                idempotency_key=idempotency_key,
                note=payload.reason,
            )
            self.session.add(ledger)
            await self.session.flush()
            return ManualPointsAdjustOut(
                ledger_id=ledger.id,
                user_id=user.id,
                direction=payload.direction,
                available_delta=delta,
                balance_after=int(account.available_points),
                rule_code=rule_code,
                created_at=ledger.created_at,
            )

        return await self._admin_write(
            action="points.manual_adjust",
            permission=PermissionCode.POINTS_ADJUST,
            target_type="user",
            target_id=payload.user_id,
            changed_fields={
                "direction": payload.direction,
                "points": payload.points,
                "rule_code": rule_code,
                "reason": payload.reason,
                "request_id": str(payload.request_id),
            },
            operation=operation,
        )

    async def feedback_eligibility(self, *, user_id: UUID) -> FeedbackEligibilityRead:
        completed_count = int(
            (
                await self.session.scalar(
                    select(func.count(Order.id)).where(
                        Order.user_id == user_id,
                        Order.order_mode == "direct_meetup",
                        Order.status == "completed",
                    )
                )
            )
            or 0
        )
        if completed_count > 0:
            return FeedbackEligibilityRead(can_submit=True, completed_direct_count=completed_count)
        return FeedbackEligibilityRead(
            can_submit=False,
            completed_direct_count=0,
            reason="僅限已有已完成交易訂單的會員發表評價",
        )

    async def _resolve_feedback_images(self, rows: list[CustomerFeedback]) -> dict[UUID, list[FeedbackImageRead]]:
        asset_ids: list[UUID] = []
        parsed_by_feedback: dict[UUID, list[UUID]] = {}
        for row in rows:
            ids: list[UUID] = []
            for raw_id in row.image_asset_ids or []:
                try:
                    parsed = UUID(str(raw_id))
                except ValueError:
                    continue
                ids.append(parsed)
                asset_ids.append(parsed)
            parsed_by_feedback[row.id] = ids

        assets_by_id: dict[UUID, Asset] = {}
        if asset_ids:
            unique_ids = list(set(asset_ids))
            assets_by_id = {
                asset.id: asset
                for asset in (await self.session.scalars(select(Asset).where(Asset.id.in_(unique_ids)))).all()
            }

        result: dict[UUID, list[FeedbackImageRead]] = {}
        for row in rows:
            images: list[FeedbackImageRead] = []
            for asset_id in parsed_by_feedback.get(row.id, []):
                asset = assets_by_id.get(asset_id)
                if asset is not None:
                    images.append(FeedbackImageRead(asset_id=asset.id, url=asset.url, thumb_url=asset.thumb_url))
            result[row.id] = images
        return result

    async def list_public_feedbacks(self, *, page: int, page_size: int) -> PageResult[PublicFeedbackRead]:
        total = int(
            (
                await self.session.scalar(
                    select(func.count()).select_from(CustomerFeedback).where(CustomerFeedback.is_visible.is_(True))
                )
            )
            or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(CustomerFeedback)
                    .where(CustomerFeedback.is_visible.is_(True))
                    .order_by(CustomerFeedback.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        images_map = await self._resolve_feedback_images(rows)
        items = [
            PublicFeedbackRead(
                id=row.id,
                author_name=row.author_name_snapshot,
                content=row.content,
                images=images_map.get(row.id, []),
                admin_reply=row.admin_reply,
                replied_at=row.replied_at,
                created_at=row.created_at,
            )
            for row in rows
        ]
        return PageResult.create(items=items, total=total, page=page, page_size=page_size)

    async def create_feedback(self, *, user_id: UUID, payload: FeedbackCreateIn) -> PublicFeedbackRead:
        async with transaction_scope(self.session):
            user = (
                await self.session.scalars(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
            ).one_or_none()
            if user is None or not user.is_active:
                raise AppException(status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="当前账号不可用")

            completed_count = int(
                (
                    await self.session.scalar(
                        select(func.count(Order.id)).where(
                            Order.user_id == user_id,
                            Order.order_mode == "direct_meetup",
                            Order.status == "completed",
                        )
                    )
                )
                or 0
            )
            if completed_count <= 0:
                raise AppException(
                    status_code=403,
                    code=ErrorCode.PERMISSION_DENIED,
                    message="僅限已有已完成交易訂單的會員發表評價",
                )

            images: list[FeedbackImageRead] = []
            if payload.image_asset_ids:
                assets = list(
                    (
                        await self.session.scalars(
                            select(Asset)
                            .where(Asset.id.in_(payload.image_asset_ids))
                            .with_for_update()
                            .execution_options(populate_existing=True)
                        )
                    ).all()
                )
                assets_by_id = {asset.id: asset for asset in assets}
                for asset_id in payload.image_asset_ids:
                    asset = assets_by_id.get(asset_id)
                    if (
                        asset is None
                        or asset.scene != UploadScene.FEEDBACK.value
                        or asset.uploader_type != UploaderType.USER.value
                        or asset.uploader_id != user_id
                    ):
                        raise AppException(
                            status_code=422,
                            code=ErrorCode.VALIDATION_ERROR,
                            message="反馈附图无效或不属于当前会员上传的反馈图片",
                        )
                    images.append(FeedbackImageRead(asset_id=asset.id, url=asset.url, thumb_url=asset.thumb_url))

            feedback = CustomerFeedback(
                id=new_uuid7(),
                user_id=user.id,
                author_name_snapshot=(user.display_name or user.username)[:100],
                content=payload.content,
                image_asset_ids=[str(item) for item in payload.image_asset_ids],
                is_visible=True,
                revision=1,
            )
            self.session.add(feedback)
            await self.session.flush()
            return PublicFeedbackRead(
                id=feedback.id,
                author_name=feedback.author_name_snapshot,
                content=feedback.content,
                images=images,
                admin_reply=feedback.admin_reply,
                replied_at=feedback.replied_at,
                created_at=feedback.created_at,
            )

    async def admin_list_feedbacks(
        self,
        *,
        page: int,
        page_size: int,
        is_visible: bool | None = None,
        has_reply: bool | None = None,
        keyword: str | None = None,
    ) -> PageResult[AdminFeedbackRead]:
        filters: list[ColumnElement[bool]] = []
        if is_visible is not None:
            filters.append(CustomerFeedback.is_visible.is_(is_visible))
        if has_reply is True:
            filters.append(CustomerFeedback.admin_reply.is_not(None))
        elif has_reply is False:
            filters.append(CustomerFeedback.admin_reply.is_(None))
        if keyword and keyword.strip():
            pattern = f"%{keyword.strip()}%"
            filters.append(
                or_(
                    CustomerFeedback.author_name_snapshot.ilike(pattern),
                    CustomerFeedback.content.ilike(pattern),
                    CustomerFeedback.admin_reply.ilike(pattern),
                )
            )
        total = int(
            (await self.session.scalar(select(func.count()).select_from(CustomerFeedback).where(*filters))) or 0
        )
        rows = list(
            (
                await self.session.scalars(
                    select(CustomerFeedback)
                    .where(*filters)
                    .order_by(CustomerFeedback.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        images_map = await self._resolve_feedback_images(rows)
        items = [
            AdminFeedbackRead(
                id=row.id,
                user_id=row.user_id,
                author_name=row.author_name_snapshot,
                content=row.content,
                images=images_map.get(row.id, []),
                is_visible=row.is_visible,
                admin_reply=row.admin_reply,
                replied_at=row.replied_at,
                replied_by_id=row.replied_by_id,
                revision=row.revision,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ]
        return PageResult.create(items=items, total=total, page=page, page_size=page_size)

    async def admin_reply_feedback(self, feedback_id: UUID, payload: FeedbackReplyIn) -> AdminFeedbackRead:
        async def operation() -> AdminFeedbackRead:
            row = (
                await self.session.scalars(
                    select(CustomerFeedback)
                    .where(CustomerFeedback.id == feedback_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="客户反馈不存在")
            if row.revision != payload.revision:
                raise AppException(
                    status_code=409, code=ErrorCode.STATE_CONFLICT, message="该反馈已被其他管理员修改，请刷新后重试"
                )
            row.admin_reply = payload.admin_reply
            if payload.admin_reply is not None:
                row.replied_at = datetime.now(UTC)
                row.replied_by_id = self.actor_id
            else:
                row.replied_at = None
                row.replied_by_id = None
            row.revision += 1
            await self.session.flush()
            images_map = await self._resolve_feedback_images([row])
            return AdminFeedbackRead(
                id=row.id,
                user_id=row.user_id,
                author_name=row.author_name_snapshot,
                content=row.content,
                images=images_map.get(row.id, []),
                is_visible=row.is_visible,
                admin_reply=row.admin_reply,
                replied_at=row.replied_at,
                replied_by_id=row.replied_by_id,
                revision=row.revision,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )

        return await self._admin_write(
            action="feedback.reply",
            permission=PermissionCode.FEEDBACKS_UPDATE,
            target_type="customer_feedback",
            target_id=feedback_id,
            changed_fields={"has_reply": payload.admin_reply is not None},
            operation=operation,
        )

    async def admin_batch_visibility(self, payload: FeedbackBatchVisibilityIn) -> BatchCompleted:
        target_ids = [item.id for item in payload.targets]
        if len(target_ids) != len(set(target_ids)):
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="批量目标中存在重复 ID")
        revision_by_id = {item.id: item.revision for item in payload.targets}

        async def operation() -> BatchCompleted:
            rows = list(
                (
                    await self.session.scalars(
                        select(CustomerFeedback)
                        .where(CustomerFeedback.id.in_(target_ids))
                        .order_by(CustomerFeedback.id)
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                ).all()
            )
            if len(rows) != len(target_ids):
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="部分客户反馈不存在")
            for row in rows:
                if row.revision != revision_by_id[row.id]:
                    raise AppException(
                        status_code=409, code=ErrorCode.STATE_CONFLICT, message="部分客户反馈版本已变更，请刷新后重试"
                    )
            for row in rows:
                row.is_visible = payload.is_visible
                row.revision += 1
            await self.session.flush()
            return BatchCompleted(completed_count=len(rows))

        return await self._admin_write(
            action="feedback.visibility_batch",
            permission=PermissionCode.FEEDBACKS_UPDATE,
            target_type="customer_feedback_batch",
            target_id=None,
            changed_fields={"ids": [str(item) for item in target_ids], "is_visible": payload.is_visible},
            operation=operation,
        )

    async def admin_delete_feedback(self, feedback_id: UUID) -> bool:
        async def operation() -> bool:
            row = (
                await self.session.scalars(
                    select(CustomerFeedback)
                    .where(CustomerFeedback.id == feedback_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).one_or_none()
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="客户反馈不存在")
            await self.session.delete(row)
            await self.session.flush()
            return True

        return await self._admin_write(
            action="feedback.delete",
            permission=PermissionCode.FEEDBACKS_DELETE,
            target_type="customer_feedback",
            target_id=feedback_id,
            changed_fields={"deleted": True},
            operation=operation,
        )

    async def admin_batch_delete_feedbacks(self, payload: FeedbackBatchDeleteIn) -> BatchCompleted:
        target_ids = [item.id for item in payload.targets]
        if len(target_ids) != len(set(target_ids)):
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="批量目标中存在重复 ID")
        revision_by_id = {item.id: item.revision for item in payload.targets}

        async def operation() -> BatchCompleted:
            rows = list(
                (
                    await self.session.scalars(
                        select(CustomerFeedback)
                        .where(CustomerFeedback.id.in_(target_ids))
                        .order_by(CustomerFeedback.id)
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                ).all()
            )
            if len(rows) != len(target_ids):
                raise AppException(status_code=404, code=ErrorCode.NOT_FOUND, message="部分客户反馈不存在")
            for row in rows:
                if row.revision != revision_by_id[row.id]:
                    raise AppException(
                        status_code=409, code=ErrorCode.STATE_CONFLICT, message="部分客户反馈版本已变更，请刷新后重试"
                    )
            for row in rows:
                await self.session.delete(row)
            await self.session.flush()
            return BatchCompleted(completed_count=len(rows))

        return await self._admin_write(
            action="feedback.delete_batch",
            permission=PermissionCode.FEEDBACKS_DELETE,
            target_type="customer_feedback_batch",
            target_id=None,
            changed_fields={"ids": [str(item) for item in target_ids], "deleted": True},
            operation=operation,
        )


__all__ = ["MemberEngagementService", "PointsRuleDirection"]
