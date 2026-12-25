"""广告分类与广告内容应用用例服务。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import TypeVar, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.batch import ActiveStatusBatch, BatchCompleted, VersionedBatch
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.db.models.advertising import Ad, AdCategory
from app.db.models.asset import Asset
from app.db.repositories.advertising import AdReferenceSnapshot, AdvertisingRepository
from app.db.repositories.commerce_access import CommerceAccessRepository
from app.domains.admin.permissions import PermissionCode
from app.services.admin_audit import AdminAuditCoordinator
from app.services.advertising_schemas import (
    AdAudienceType,
    AdCategoryCreate,
    AdCategoryRead,
    AdCategoryUpdate,
    AdDeliveryStatus,
    AdInput,
    AdLayoutType,
    AdLinkType,
    AdRead,
    AdUpdate,
    PublicAdCategoryRead,
    PublicAdRead,
)

T = TypeVar("T")

_ALLOWED_AD_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp"})
_MAX_AD_IMAGE_BYTES = 5 * 1024 * 1024


class AdvertisingService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        audit: AdminAuditCoordinator | None = None,
        actor_id: UUID | None = None,
    ) -> None:
        self.session = session
        self.repo = AdvertisingRepository(session)
        self.access = CommerceAccessRepository(session)
        self.audit = audit
        self.actor_id = actor_id

    async def _write(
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

    @staticmethod
    def _validate_ad_asset(asset: Asset | None) -> Asset:
        if asset is None:
            raise AppException(status_code=404, code=ErrorCode.ASSET_NOT_FOUND, message="广告图片资产不存在")
        if asset.uploader_type not in {"admin", "system"} or asset.scene != "product":
            raise AppException(
                status_code=422, code=ErrorCode.AD_IMAGE_REJECTED, message="广告图片必须来自管理端商品素材资产"
            )
        if asset.mime_type not in _ALLOWED_AD_IMAGE_MIMES:
            raise AppException(
                status_code=422, code=ErrorCode.AD_IMAGE_REJECTED, message="广告图片仅支持 JPG、PNG、WebP 格式"
            )
        if asset.file_size > _MAX_AD_IMAGE_BYTES:
            raise AppException(
                status_code=422, code=ErrorCode.AD_IMAGE_REJECTED, message="广告图片单图体积不能超过 5 MiB"
            )
        if asset.width is None or asset.height is None or asset.width <= 0 or asset.height <= 0:
            raise AppException(
                status_code=422, code=ErrorCode.AD_IMAGE_REJECTED, message="广告图片缺少已核验尺寸信息，请重新上传"
            )
        if asset.frame_count != 1:
            raise AppException(
                status_code=422, code=ErrorCode.AD_IMAGE_REJECTED, message="广告图片仅支持静态图片，不支持动图"
            )
        return asset

    @staticmethod
    def _target_invalid_reason(ad: Ad, snapshot: AdReferenceSnapshot) -> str | None:
        ad_category = snapshot.categories.get(ad.category_id)
        if ad_category is None or not ad_category.is_active:
            return "所属广告分类已停用"
        if ad.image_asset_id not in snapshot.assets:
            return "图片资产不存在"
        if ad.link_type == "product":
            product = snapshot.products.get(ad.target_product_id) if ad.target_product_id else None
            if product is None:
                return "绑定商品不存在"
            if product.status != "on_sale":
                return "绑定商品未上架"
            if product.category_id not in snapshot.visible_product_category_ids:
                return "绑定商品所属分类已停用"
        elif ad.link_type == "category":
            category = snapshot.product_categories.get(ad.target_category_id) if ad.target_category_id else None
            if category is None:
                return "绑定商品分类不存在"
            if category.id not in snapshot.visible_product_category_ids:
                return "绑定商品分类或其上级分类已停用"
        return None

    @classmethod
    def _evaluate_delivery(
        cls, ad: Ad, snapshot: AdReferenceSnapshot, now: datetime
    ) -> tuple[AdDeliveryStatus, str | None]:
        if not ad.is_active:
            return "disabled", None
        invalid_reason = cls._target_invalid_reason(ad, snapshot)
        if invalid_reason is not None:
            return "target_invalid", invalid_reason
        if ad.starts_at is not None and ad.starts_at > now:
            return "scheduled", None
        if ad.ends_at is not None and ad.ends_at <= now:
            return "expired", None
        return "live", None

    @classmethod
    def _to_ad_read(cls, ad: Ad, snapshot: AdReferenceSnapshot, now: datetime) -> AdRead:
        ad_category = snapshot.categories.get(ad.category_id)
        asset = snapshot.assets.get(ad.image_asset_id)
        if ad_category is None or asset is None:
            raise AppException(
                status_code=409, code=ErrorCode.STATE_CONFLICT, message="广告关联分类或图片缺失，请核对数据"
            )
        product = snapshot.products.get(ad.target_product_id) if ad.target_product_id else None
        product_category = snapshot.product_categories.get(ad.target_category_id) if ad.target_category_id else None
        status, invalid_reason = cls._evaluate_delivery(ad, snapshot, now)
        return AdRead(
            id=ad.id,
            category_id=ad.category_id,
            category_code=ad_category.code,
            category_name=ad_category.name,
            category_is_active=ad_category.is_active,
            title=ad.title,
            subtitle=ad.subtitle,
            image_asset_id=ad.image_asset_id,
            image_url=asset.url,
            image_thumb_url=asset.thumb_url if asset else None,
            image_width=asset.width if asset else None,
            image_height=asset.height if asset else None,
            bg_color=ad.bg_color,
            link_type=cast(AdLinkType, ad.link_type),
            target_product_id=ad.target_product_id,
            target_product_name=product.name if product else None,
            target_category_id=ad.target_category_id,
            target_category_name=product_category.name if product_category else None,
            link_value=ad.link_value,
            audience_type=cast(AdAudienceType, ad.audience_type),
            starts_at=ad.starts_at,
            ends_at=ad.ends_at,
            sort_order=ad.sort_order,
            is_active=ad.is_active,
            delivery_status=status,
            invalid_reason=invalid_reason,
            remark=ad.remark,
            revision=ad.revision,
            created_at=ad.created_at,
            updated_at=ad.updated_at,
        )

    @staticmethod
    def _to_public_ad(ad: Ad, snapshot: AdReferenceSnapshot) -> PublicAdRead:
        asset = snapshot.assets[ad.image_asset_id]
        return PublicAdRead(
            id=ad.id,
            title=ad.title,
            subtitle=ad.subtitle,
            image_url=asset.url,
            image_thumb_url=asset.thumb_url,
            image_width=asset.width,
            image_height=asset.height,
            bg_color=ad.bg_color,
            link_type=cast(AdLinkType, ad.link_type),
            target_product_id=ad.target_product_id,
            target_category_id=ad.target_category_id,
            link_value=ad.link_value,
        )

    async def _ad_batches(self, category_ids: list[UUID]) -> AsyncIterator[list[Ad]]:
        offset = 0
        while category_ids:
            rows = await self.repo.list_ads_by_category_ids(category_ids, offset=offset, limit=200)
            if not rows:
                break
            yield rows
            if len(rows) < 200:
                break
            offset += len(rows)

    async def _build_category_reads(self, categories: list[AdCategory]) -> list[AdCategoryRead]:
        if not categories:
            return []
        now = datetime.now(UTC)
        total_by_cat: dict[UUID, int] = {}
        live_by_cat: dict[UUID, int] = {}
        async for ads in self._ad_batches([item.id for item in categories]):
            snapshot = await self.repo.load_reference_snapshot(ads)
            for ad in ads:
                total_by_cat[ad.category_id] = total_by_cat.get(ad.category_id, 0) + 1
                status, _ = self._evaluate_delivery(ad, snapshot, now)
                if status == "live":
                    live_by_cat[ad.category_id] = live_by_cat.get(ad.category_id, 0) + 1
        return [
            AdCategoryRead.model_validate(item).model_copy(
                update={
                    "ad_count": total_by_cat.get(item.id, 0),
                    "live_ad_count": live_by_cat.get(item.id, 0),
                }
            )
            for item in categories
        ]

    # ---------- 公开投放查询 ----------

    async def public_category(self, code: str, *, is_member: bool) -> PublicAdCategoryRead:
        results = await self.public_categories([code], is_member=is_member)
        return results[0]

    async def public_categories(self, codes: list[str], *, is_member: bool) -> list[PublicAdCategoryRead]:
        normalized = [item.strip().lower() for item in codes if item.strip()]
        if not normalized:
            return []
        categories = await self.repo.get_categories_by_codes(normalized)
        by_code = {item.code: item for item in categories if item.is_active}
        active_categories = list(by_code.values())
        max_items = {item.id: item.max_items for item in active_categories}
        now = datetime.now(UTC)

        ads_by_cat: dict[UUID, list[PublicAdRead]] = {}
        async for ads in self._ad_batches([item.id for item in active_categories]):
            snapshot = await self.repo.load_reference_snapshot(ads)
            for ad in ads:
                if ad.image_asset_id not in snapshot.assets:
                    raise AppException(
                        status_code=409, code=ErrorCode.STATE_CONFLICT, message="广告图片关联缺失，请核对数据"
                    )
                if len(ads_by_cat.get(ad.category_id, [])) >= max_items[ad.category_id]:
                    continue
                status, _ = self._evaluate_delivery(ad, snapshot, now)
                if status != "live":
                    continue
                if ad.audience_type == "guest_only" and is_member:
                    continue
                if ad.audience_type == "member_only" and not is_member:
                    continue
                ads_by_cat.setdefault(ad.category_id, []).append(self._to_public_ad(ad, snapshot))
            if all(len(ads_by_cat.get(key, [])) >= limit for key, limit in max_items.items()):
                break

        result: list[PublicAdCategoryRead] = []
        for code in normalized:
            category = by_code.get(code)
            if category is None:
                result.append(
                    PublicAdCategoryRead(
                        code=code,
                        name="",
                        layout_type="carousel",
                        recommended_width=None,
                        recommended_height=None,
                        items=[],
                    )
                )
                continue
            items = ads_by_cat.get(category.id, [])[: category.max_items]
            result.append(
                PublicAdCategoryRead(
                    code=category.code,
                    name=category.name,
                    layout_type=cast(AdLayoutType, category.layout_type),
                    recommended_width=category.recommended_width,
                    recommended_height=category.recommended_height,
                    items=items,
                )
            )
        return result

    # ---------- 管理端：广告分类 ----------

    async def admin_category_page(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        is_active: bool | None = None,
    ) -> PageResult[AdCategoryRead]:
        cleaned = search.strip() if search and search.strip() else None
        rows, total = await self.repo.list_categories(
            page=page, page_size=page_size, search=cleaned, is_active=is_active
        )
        items = await self._build_category_reads(rows)
        return PageResult.create(items=items, page=page, page_size=page_size, total=total)

    async def admin_all_categories(self) -> list[AdCategoryRead]:
        rows = await self.repo.all_categories()
        return await self._build_category_reads(rows)

    async def create_category(self, data: AdCategoryCreate) -> AdCategoryRead:
        async def operation() -> AdCategoryRead:
            existing = await self.repo.get_category_by_code(data.code)
            if existing is not None:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.AD_CATEGORY_CODE_CONFLICT,
                    message=f"广告分类编码「{data.code}」已存在",
                )
            row = AdCategory(
                id=new_uuid7(),
                code=data.code,
                name=data.name,
                description=data.description,
                layout_type=data.layout_type,
                max_items=data.max_items,
                recommended_width=data.recommended_width,
                recommended_height=data.recommended_height,
                sort_order=data.sort_order,
                is_active=data.is_active,
                revision=1,
            )
            try:
                await self.repo.save_category(row)
            except IntegrityError as exc:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.AD_CATEGORY_CODE_CONFLICT,
                    message=f"广告分类编码「{data.code}」已存在",
                ) from exc
            return (await self._build_category_reads([row]))[0]

        return await self._write(
            action="ad-categories:create",
            permission=PermissionCode.ADS_CREATE,
            target_type="ad_category",
            target_id=None,
            changed_fields=data.model_dump(mode="json"),
            operation=operation,
        )

    async def update_category(self, category_id: UUID, data: AdCategoryUpdate) -> AdCategoryRead:
        async def operation() -> AdCategoryRead:
            row = await self.repo.get_category(category_id, for_update=True)
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.AD_CATEGORY_NOT_FOUND, message="广告分类不存在")
            if row.revision != data.revision:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.AD_CATEGORY_REVISION_CONFLICT,
                    message="广告分类已被其他管理员修改，请刷新后重试",
                )
            row.name = data.name
            row.description = data.description
            row.layout_type = data.layout_type
            row.max_items = data.max_items
            row.recommended_width = data.recommended_width
            row.recommended_height = data.recommended_height
            row.sort_order = data.sort_order
            row.is_active = data.is_active
            row.revision += 1
            await self.repo.save_category(row)
            return (await self._build_category_reads([row]))[0]

        return await self._write(
            action="ad-categories:update",
            permission=PermissionCode.ADS_UPDATE,
            target_type="ad_category",
            target_id=category_id,
            changed_fields=data.model_dump(mode="json"),
            operation=operation,
        )

    async def set_categories_active_batch(self, data: ActiveStatusBatch) -> BatchCompleted:
        async def operation() -> BatchCompleted:
            ordered = sorted(data.targets, key=lambda item: item.id)
            rows = await self.repo.get_categories_for_update([item.id for item in ordered])
            if len(rows) != len(ordered):
                raise AppException(
                    status_code=404, code=ErrorCode.AD_CATEGORY_NOT_FOUND, message="一个或多个广告分类不存在"
                )
            by_id = {row.id: row for row in rows}
            for target in ordered:
                row = by_id[target.id]
                if row.revision != target.revision:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.AD_CATEGORY_REVISION_CONFLICT,
                        message="选中的广告分类版本已变更，请刷新后重试",
                    )
            for target in ordered:
                row = by_id[target.id]
                row.is_active = data.is_active
                row.revision += 1
                await self.repo.save_category(row)
            return BatchCompleted(completed_count=len(ordered))

        return await self._write(
            action="ad-categories:status-batch",
            permission=PermissionCode.ADS_UPDATE,
            target_type="ad_category_batch",
            target_id=None,
            changed_fields={
                "target_ids": [str(item.id) for item in data.targets],
                "is_active": data.is_active,
            },
            operation=operation,
        )

    async def delete_category(self, category_id: UUID) -> None:
        async def operation() -> None:
            row = await self.repo.get_category(category_id, for_update=True)
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.AD_CATEGORY_NOT_FOUND, message="广告分类不存在")
            ad_count = await self.repo.count_ads_in_category(category_id)
            if ad_count > 0:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.STATE_CONFLICT,
                    message=f"该广告分类下仍有 {ad_count} 条广告，请先移出或删除下属广告后再删除分类",
                )
            await self.repo.delete_category(row)

        await self._write(
            action="ad-categories:delete",
            permission=PermissionCode.ADS_DELETE,
            target_type="ad_category",
            target_id=category_id,
            changed_fields={"deleted": True},
            operation=operation,
        )

    # ---------- 管理端：广告内容 ----------

    async def admin_ad_page(
        self,
        *,
        page: int,
        page_size: int,
        category_id: UUID | None = None,
        delivery_status: AdDeliveryStatus | None = None,
        link_type: AdLinkType | None = None,
        search: str | None = None,
    ) -> PageResult[AdRead]:
        cleaned = search.strip() if search and search.strip() else None
        now = datetime.now(UTC)
        start = (page - 1) * page_size
        total = 0
        offset = 0
        reads = []
        while True:
            rows = await self.repo.list_ads_filtered(
                category_id=category_id,
                link_type=link_type,
                search=cleaned,
                offset=offset,
                limit=200,
            )
            if not rows:
                break
            snapshot = await self.repo.load_reference_snapshot(rows)
            for ad in rows:
                state, _ = self._evaluate_delivery(ad, snapshot, now)
                if delivery_status is not None and state != delivery_status:
                    continue
                if start <= total < start + page_size:
                    reads.append(self._to_ad_read(ad, snapshot, now))
                total += 1
            offset += len(rows)
            if len(rows) < 200:
                break
        return PageResult.create(items=reads, page=page, page_size=page_size, total=total)

    async def admin_ad_detail(self, ad_id: UUID) -> AdRead:
        ad = await self.repo.get_ad(ad_id)
        if ad is None:
            raise AppException(status_code=404, code=ErrorCode.AD_NOT_FOUND, message="广告不存在")
        snapshot = await self.repo.load_reference_snapshot([ad])
        return self._to_ad_read(ad, snapshot, datetime.now(UTC))

    async def _validate_ad_references(self, data: AdInput) -> None:
        ad_category = await self.repo.get_category(data.category_id, for_update=True)
        if ad_category is None:
            raise AppException(status_code=404, code=ErrorCode.AD_CATEGORY_NOT_FOUND, message="所属广告分类不存在")
        assets = await self.access.get_images_for_update([data.image_asset_id])
        self._validate_ad_asset(assets[0] if assets else None)
        if data.link_type == "product" and data.target_product_id is not None:
            if not await self.repo.product_exists(data.target_product_id):
                raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="绑定的目标商品不存在")
        if data.link_type == "category" and data.target_category_id is not None:
            if not await self.repo.product_category_exists(data.target_category_id):
                raise AppException(
                    status_code=404, code=ErrorCode.CATEGORY_NOT_FOUND, message="绑定的目标商品分类不存在"
                )

    async def create_ad(self, data: AdInput) -> AdRead:
        async def operation() -> AdRead:
            await self._validate_ad_references(data)
            row = Ad(
                id=new_uuid7(),
                category_id=data.category_id,
                title=data.title,
                subtitle=data.subtitle,
                image_asset_id=data.image_asset_id,
                bg_color=data.bg_color,
                link_type=data.link_type,
                target_product_id=data.target_product_id,
                target_category_id=data.target_category_id,
                link_value=data.link_value,
                audience_type=data.audience_type,
                starts_at=data.starts_at,
                ends_at=data.ends_at,
                sort_order=data.sort_order,
                is_active=data.is_active,
                remark=data.remark,
                revision=1,
            )
            await self.repo.save_ad(row)
            snapshot = await self.repo.load_reference_snapshot([row])
            return self._to_ad_read(row, snapshot, datetime.now(UTC))

        return await self._write(
            action="ads:create",
            permission=PermissionCode.ADS_CREATE,
            target_type="ad",
            target_id=None,
            changed_fields=data.model_dump(mode="json"),
            operation=operation,
        )

    async def update_ad(self, ad_id: UUID, data: AdUpdate) -> AdRead:
        async def operation() -> AdRead:
            row = await self.repo.get_ad(ad_id, for_update=True)
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.AD_NOT_FOUND, message="广告不存在")
            if row.revision != data.revision:
                raise AppException(
                    status_code=409, code=ErrorCode.AD_REVISION_CONFLICT, message="广告已被其他管理员修改，请刷新后重试"
                )
            await self._validate_ad_references(data)
            row.category_id = data.category_id
            row.title = data.title
            row.subtitle = data.subtitle
            row.image_asset_id = data.image_asset_id
            row.bg_color = data.bg_color
            row.link_type = data.link_type
            row.target_product_id = data.target_product_id
            row.target_category_id = data.target_category_id
            row.link_value = data.link_value
            row.audience_type = data.audience_type
            row.starts_at = data.starts_at
            row.ends_at = data.ends_at
            row.sort_order = data.sort_order
            row.is_active = data.is_active
            row.remark = data.remark
            row.revision += 1
            await self.repo.save_ad(row)
            snapshot = await self.repo.load_reference_snapshot([row])
            return self._to_ad_read(row, snapshot, datetime.now(UTC))

        return await self._write(
            action="ads:update",
            permission=PermissionCode.ADS_UPDATE,
            target_type="ad",
            target_id=ad_id,
            changed_fields=data.model_dump(mode="json"),
            operation=operation,
        )

    async def set_ads_active_batch(self, data: ActiveStatusBatch) -> BatchCompleted:
        async def operation() -> BatchCompleted:
            ordered = sorted(data.targets, key=lambda item: item.id)
            rows = await self.repo.get_ads_for_update([item.id for item in ordered])
            if len(rows) != len(ordered):
                raise AppException(status_code=404, code=ErrorCode.AD_NOT_FOUND, message="一条或多条广告不存在")
            by_id = {row.id: row for row in rows}
            for target in ordered:
                row = by_id[target.id]
                if row.revision != target.revision:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.AD_REVISION_CONFLICT,
                        message="选中的广告版本已变更，请刷新后重试",
                    )
            for target in ordered:
                row = by_id[target.id]
                row.is_active = data.is_active
                row.revision += 1
                await self.repo.save_ad(row)
            return BatchCompleted(completed_count=len(ordered))

        return await self._write(
            action="ads:status-batch",
            permission=PermissionCode.ADS_UPDATE,
            target_type="ad_batch",
            target_id=None,
            changed_fields={
                "target_ids": [str(item.id) for item in data.targets],
                "is_active": data.is_active,
            },
            operation=operation,
        )

    async def delete_ad(self, ad_id: UUID) -> None:
        async def operation() -> None:
            row = await self.repo.get_ad(ad_id, for_update=True)
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.AD_NOT_FOUND, message="广告不存在")
            await self.repo.delete_ad(row)

        await self._write(
            action="ads:delete",
            permission=PermissionCode.ADS_DELETE,
            target_type="ad",
            target_id=ad_id,
            changed_fields={"deleted": True},
            operation=operation,
        )

    async def delete_ads_batch(self, data: VersionedBatch) -> BatchCompleted:
        async def operation() -> BatchCompleted:
            ordered = sorted(data.targets, key=lambda item: item.id)
            rows = await self.repo.get_ads_for_update([item.id for item in ordered])
            if len(rows) != len(ordered):
                raise AppException(status_code=404, code=ErrorCode.AD_NOT_FOUND, message="一条或多条广告不存在")
            by_id = {row.id: row for row in rows}
            for target in ordered:
                row = by_id[target.id]
                if row.revision != target.revision:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.AD_REVISION_CONFLICT,
                        message="选中的广告版本已变更，请刷新后重试",
                    )
            for target in ordered:
                await self.repo.delete_ad(by_id[target.id])
            return BatchCompleted(completed_count=len(ordered))

        return await self._write(
            action="ads:delete-batch",
            permission=PermissionCode.ADS_DELETE,
            target_type="ad_batch",
            target_id=None,
            changed_fields={
                "target_ids": [str(item.id) for item in data.targets],
                "deleted": True,
            },
            operation=operation,
        )


__all__ = ["AdvertisingService"]
