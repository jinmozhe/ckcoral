"""内容碎片（block）应用用例服务。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TypeVar, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.batch import ActiveStatusBatch, BatchCompleted, VersionedBatch
from app.core.block_html import (
    BLOCK_HTML_FORMAT,
    extract_block_preview,
    parse_and_sanitize_block_html,
    strip_block_html_for_public,
)
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.db.models.asset import Asset
from app.db.models.content_block import ContentBlock
from app.db.repositories.commerce_access import CommerceAccessRepository
from app.db.repositories.content_block import ContentBlockRepository
from app.domains.admin.permissions import PermissionCode
from app.services.admin_audit import AdminAuditCoordinator
from app.services.content_block_schemas import (
    ContentBlockCreate,
    ContentBlockDeliveryStatus,
    ContentBlockFormat,
    ContentBlockListItem,
    ContentBlockRead,
    ContentBlockUpdate,
    PublicContentBlockRead,
)

T = TypeVar("T")

_ALLOWED_BLOCK_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp"})
_ALLOWED_BLOCK_IMAGE_SCENES = frozenset({"article", "product"})
_MAX_BLOCK_IMAGE_BYTES = 5 * 1024 * 1024


class ContentBlockService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        audit: AdminAuditCoordinator | None = None,
        actor_id: UUID | None = None,
    ) -> None:
        self.session = session
        self.repo = ContentBlockRepository(session)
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
    def _validate_block_asset(asset: Asset | None) -> Asset:
        if asset is None:
            raise AppException(status_code=404, code=ErrorCode.ASSET_NOT_FOUND, message="碎片引用的图片资产不存在")
        if asset.uploader_type not in {"admin", "system"} or asset.scene not in _ALLOWED_BLOCK_IMAGE_SCENES:
            raise AppException(
                status_code=422,
                code=ErrorCode.CONTENT_BLOCK_IMAGE_REJECTED,
                message="碎片图片必须来自管理端文章或商品素材资产",
            )
        if asset.mime_type not in _ALLOWED_BLOCK_IMAGE_MIMES:
            raise AppException(
                status_code=422,
                code=ErrorCode.CONTENT_BLOCK_IMAGE_REJECTED,
                message="碎片图片仅支持 JPG、PNG、WebP 静态格式",
            )
        if asset.file_size > _MAX_BLOCK_IMAGE_BYTES:
            raise AppException(
                status_code=422,
                code=ErrorCode.CONTENT_BLOCK_IMAGE_REJECTED,
                message="碎片单张图片体积不能超过 5 MiB",
            )
        if asset.width is None or asset.height is None or asset.width <= 0 or asset.height <= 0:
            raise AppException(
                status_code=422,
                code=ErrorCode.CONTENT_BLOCK_IMAGE_REJECTED,
                message="碎片图片缺少已核验尺寸信息，请重新上传",
            )
        if asset.frame_count != 1:
            raise AppException(
                status_code=422,
                code=ErrorCode.CONTENT_BLOCK_IMAGE_REJECTED,
                message="碎片图片仅支持静态图片，不支持动图",
            )
        return asset

    @staticmethod
    def _evaluate_delivery(block: ContentBlock, now: datetime) -> ContentBlockDeliveryStatus:
        if not block.is_active:
            return "disabled"
        if block.starts_at is not None and block.starts_at > now:
            return "scheduled"
        if block.ends_at is not None and block.ends_at <= now:
            return "expired"
        return "live"

    @classmethod
    def _is_public_live(cls, block: ContentBlock | None, now: datetime) -> bool:
        if block is None or not block.content_html:
            return False
        return cls._evaluate_delivery(block, now) == "live"

    @classmethod
    def _to_list_item(
        cls,
        block: ContentBlock,
        *,
        asset_count: int,
        now: datetime,
    ) -> ContentBlockListItem:
        preview, image_count = extract_block_preview(block.content_html)
        return ContentBlockListItem(
            id=block.id,
            code=block.code,
            name=block.name,
            description=block.description,
            content_format=cast(ContentBlockFormat, block.content_format),
            plain_text_preview=preview,
            image_count=image_count,
            asset_count=asset_count,
            is_active=block.is_active,
            delivery_status=cls._evaluate_delivery(block, now),
            starts_at=block.starts_at,
            ends_at=block.ends_at,
            remark=block.remark,
            revision=block.revision,
            created_at=block.created_at,
            updated_at=block.updated_at,
        )

    @classmethod
    def _to_read(
        cls,
        block: ContentBlock,
        *,
        asset_count: int,
        now: datetime,
    ) -> ContentBlockRead:
        preview, image_count = extract_block_preview(block.content_html)
        return ContentBlockRead(
            id=block.id,
            code=block.code,
            name=block.name,
            description=block.description,
            content_format=cast(ContentBlockFormat, block.content_format),
            content_html=block.content_html,
            plain_text_preview=preview,
            image_count=image_count,
            asset_count=asset_count,
            is_active=block.is_active,
            delivery_status=cls._evaluate_delivery(block, now),
            starts_at=block.starts_at,
            ends_at=block.ends_at,
            remark=block.remark,
            revision=block.revision,
            created_at=block.created_at,
            updated_at=block.updated_at,
        )

    async def _prepare_html_and_lock_assets(self, raw_html: str) -> tuple[str, list[UUID]]:
        """校验碎片 HTML，按 Asset.id 升序加锁核验全部图片资产，并回写权威站内图片 URL。"""
        try:
            initial = parse_and_sanitize_block_html(raw_html)
        except ValueError as exc:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message=str(exc)) from exc

        if not initial.has_content:
            raise AppException(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message="碎片内容不能为空，请至少输入文字或插入图片",
            )

        sorted_asset_ids = sorted(initial.asset_ids)
        asset_url_map: dict[UUID, str] = {}
        if sorted_asset_ids:
            # 统一按 Asset.id 升序加 FOR UPDATE 锁，与 AssetService._delete_many 锁序一致，防止死锁。
            locked_assets = await self.access.get_images_for_update(sorted_asset_ids)
            by_id = {asset.id: asset for asset in locked_assets}
            for asset_id in sorted_asset_ids:
                valid = self._validate_block_asset(by_id.get(asset_id))
                asset_url_map[asset_id] = valid.url

        try:
            finalized = parse_and_sanitize_block_html(raw_html, asset_url_map=asset_url_map)
        except ValueError as exc:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message=str(exc)) from exc

        return finalized.normalized_html, sorted_asset_ids

    async def public_block(self, code: str) -> PublicContentBlockRead:
        cleaned_code = code.strip().lower()
        now = datetime.now(UTC)
        block = await self.repo.get_by_code(cleaned_code)
        if not self._is_public_live(block, now):
            return PublicContentBlockRead(
                code=cleaned_code,
                exists=False,
                content_format=BLOCK_HTML_FORMAT,
                content_html="",
                updated_at=None,
            )
        assert block is not None
        return PublicContentBlockRead(
            code=block.code,
            exists=True,
            content_format=cast(ContentBlockFormat, block.content_format),
            content_html=strip_block_html_for_public(block.content_html),
            updated_at=block.updated_at,
        )

    async def public_blocks(self, codes: list[str]) -> list[PublicContentBlockRead]:
        now = datetime.now(UTC)
        rows = await self.repo.get_by_codes(codes)
        by_code = {row.code: row for row in rows}
        results: list[PublicContentBlockRead] = []
        for code in codes:
            block = by_code.get(code)
            if not self._is_public_live(block, now):
                results.append(
                    PublicContentBlockRead(
                        code=code,
                        exists=False,
                        content_format=BLOCK_HTML_FORMAT,
                        content_html="",
                        updated_at=None,
                    )
                )
            else:
                assert block is not None
                results.append(
                    PublicContentBlockRead(
                        code=block.code,
                        exists=True,
                        content_format=cast(ContentBlockFormat, block.content_format),
                        content_html=strip_block_html_for_public(block.content_html),
                        updated_at=block.updated_at,
                    )
                )
        return results

    async def admin_block_page(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        delivery_status: ContentBlockDeliveryStatus | None = None,
    ) -> PageResult[ContentBlockListItem]:
        now = datetime.now(UTC)
        rows, total = await self.repo.list_admin(
            page=page,
            page_size=page_size,
            search=search,
            delivery_status=delivery_status,
            now=now,
        )
        counts = await self.repo.asset_counts_by_block_ids([row.id for row in rows])
        items = [self._to_list_item(row, asset_count=counts.get(row.id, 0), now=now) for row in rows]
        return PageResult.create(items=items, page=page, page_size=page_size, total=total)

    async def admin_block_detail(self, block_id: UUID) -> ContentBlockRead:
        now = datetime.now(UTC)
        block = await self.repo.get_by_id(block_id)
        if block is None:
            raise AppException(
                status_code=404,
                code=ErrorCode.CONTENT_BLOCK_NOT_FOUND,
                message="内容碎片不存在",
            )
        counts = await self.repo.asset_counts_by_block_ids([block.id])
        return self._to_read(block, asset_count=counts.get(block.id, 0), now=now)

    async def create_block(self, payload: ContentBlockCreate) -> ContentBlockRead:
        new_id = new_uuid7()

        async def operation() -> ContentBlockRead:
            existing = await self.repo.get_by_code(payload.code)
            if existing is not None:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.CONTENT_BLOCK_CODE_CONFLICT,
                    message=f"内容碎片编码「{payload.code}」已存在，请更换其他全站唯一编码",
                )
            final_html, sorted_asset_ids = await self._prepare_html_and_lock_assets(payload.content_html)
            block = ContentBlock(
                id=new_id,
                code=payload.code,
                name=payload.name,
                description=payload.description,
                content_format=BLOCK_HTML_FORMAT,
                content_html=final_html,
                is_active=payload.is_active,
                starts_at=payload.starts_at,
                ends_at=payload.ends_at,
                remark=payload.remark,
                revision=1,
            )
            try:
                await self.repo.add(block)
            except IntegrityError as exc:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.CONTENT_BLOCK_CODE_CONFLICT,
                    message=f"内容碎片编码「{payload.code}」已存在，请更换其他全站唯一编码",
                ) from exc
            await self.repo.replace_block_assets(block.id, sorted_asset_ids)
            return self._to_read(block, asset_count=len(sorted_asset_ids), now=datetime.now(UTC))

        return await self._write(
            action="content_block.create",
            permission=PermissionCode.BLOCKS_CREATE,
            target_type="content_block",
            target_id=new_id,
            changed_fields={"code": payload.code, "name": payload.name, "is_active": payload.is_active},
            operation=operation,
        )

    async def update_block(self, block_id: UUID, payload: ContentBlockUpdate) -> ContentBlockRead:
        async def operation() -> ContentBlockRead:
            block = await self.repo.get_by_id(block_id, for_update=True)
            if block is None:
                raise AppException(
                    status_code=404,
                    code=ErrorCode.CONTENT_BLOCK_NOT_FOUND,
                    message="内容碎片不存在",
                )
            if block.revision != payload.revision:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.CONTENT_BLOCK_REVISION_CONFLICT,
                    message="内容碎片已被他人修改，请刷新后重试",
                )
            final_html, sorted_asset_ids = await self._prepare_html_and_lock_assets(payload.content_html)
            block.name = payload.name
            block.description = payload.description
            block.content_format = BLOCK_HTML_FORMAT
            block.content_html = final_html
            block.is_active = payload.is_active
            block.starts_at = payload.starts_at
            block.ends_at = payload.ends_at
            block.remark = payload.remark
            block.revision += 1
            await self.session.flush()
            await self.repo.replace_block_assets(block.id, sorted_asset_ids)
            return self._to_read(block, asset_count=len(sorted_asset_ids), now=datetime.now(UTC))

        return await self._write(
            action="content_block.update",
            permission=PermissionCode.BLOCKS_UPDATE,
            target_type="content_block",
            target_id=block_id,
            changed_fields={"name": payload.name, "is_active": payload.is_active},
            operation=operation,
        )

    async def set_blocks_active_batch(self, payload: ActiveStatusBatch) -> BatchCompleted:
        ordered_ids = sorted(item.id for item in payload.targets)
        expected_revisions = {item.id: item.revision for item in payload.targets}

        async def operation() -> BatchCompleted:
            rows = await self.repo.get_many_for_update(ordered_ids)
            if len(rows) != len(ordered_ids):
                raise AppException(
                    status_code=404,
                    code=ErrorCode.CONTENT_BLOCK_NOT_FOUND,
                    message="部分内容碎片不存在，批量操作已取消",
                )
            for row in rows:
                if row.revision != expected_revisions[row.id]:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.CONTENT_BLOCK_REVISION_CONFLICT,
                        message="部分内容碎片版本已变化，请刷新后重试",
                    )
            for row in rows:
                row.is_active = payload.is_active
                row.revision += 1
            await self.session.flush()
            return BatchCompleted(completed_count=len(rows))

        return await self._write(
            action="content_block.batch_status",
            permission=PermissionCode.BLOCKS_UPDATE,
            target_type="content_block",
            target_id=None,
            changed_fields={"ids": [str(item) for item in ordered_ids], "is_active": payload.is_active},
            operation=operation,
        )

    async def delete_block(self, block_id: UUID) -> None:
        async def operation() -> None:
            block = await self.repo.get_by_id(block_id, for_update=True)
            if block is None:
                raise AppException(
                    status_code=404,
                    code=ErrorCode.CONTENT_BLOCK_NOT_FOUND,
                    message="内容碎片不存在",
                )
            await self.repo.delete(block)

        await self._write(
            action="content_block.delete",
            permission=PermissionCode.BLOCKS_DELETE,
            target_type="content_block",
            target_id=block_id,
            changed_fields={"deleted": True},
            operation=operation,
        )

    async def delete_blocks_batch(self, payload: VersionedBatch) -> BatchCompleted:
        ordered_ids = sorted(item.id for item in payload.targets)
        expected_revisions = {item.id: item.revision for item in payload.targets}

        async def operation() -> BatchCompleted:
            rows = await self.repo.get_many_for_update(ordered_ids)
            if len(rows) != len(ordered_ids):
                raise AppException(
                    status_code=404,
                    code=ErrorCode.CONTENT_BLOCK_NOT_FOUND,
                    message="部分内容碎片不存在，批量删除已取消",
                )
            for row in rows:
                if row.revision != expected_revisions[row.id]:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.CONTENT_BLOCK_REVISION_CONFLICT,
                        message="部分内容碎片版本已变化，请刷新后重试",
                    )
            for row in rows:
                await self.repo.delete(row)
            return BatchCompleted(completed_count=len(rows))

        return await self._write(
            action="content_block.batch_delete",
            permission=PermissionCode.BLOCKS_DELETE,
            target_type="content_block",
            target_id=None,
            changed_fields={"ids": [str(item) for item in ordered_ids], "deleted": True},
            operation=operation,
        )


__all__ = ["ContentBlockService"]
