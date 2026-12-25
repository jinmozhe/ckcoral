"""独立单页与协议内容（content_pages）应用用例服务。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.batch import ActiveStatusBatch, BatchCompleted, VersionedBatch
from app.core.block_html import (
    extract_block_preview,
    parse_and_sanitize_block_html,
    strip_block_html_for_public,
)
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.db.models.content_page import ContentPage
from app.db.repositories.content_page import ContentPageRepository
from app.domains.admin.permissions import PermissionCode
from app.services.admin_audit import AdminAuditCoordinator
from app.services.content_page_schemas import (
    ContentPageCategory,
    ContentPageCreate,
    ContentPageFormat,
    ContentPageListItem,
    ContentPageRead,
    ContentPageUpdate,
    PublicContentPageRead,
    PublicContentPageSummary,
)

T = TypeVar("T")

PAGE_HTML_FORMAT: ContentPageFormat = "page_html_v1"
PROTECTED_SLUGS = frozenset({"term"})


class ContentPageService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        audit: AdminAuditCoordinator | None = None,
        actor_id: UUID | None = None,
    ) -> None:
        self.session = session
        self.repo = ContentPageRepository(session)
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
    def _sanitize_html(raw_html: str) -> str:
        try:
            parsed = parse_and_sanitize_block_html(raw_html)
        except ValueError as exc:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message=str(exc)) from exc
        if parsed.asset_ids:
            # 独立单页正文暂不允许未绑定引用追踪的内联资产图，防止孤儿图引用失效
            raise AppException(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message="独立单页正文请使用纯文字、标题、列表与安全超链接",
            )
        return parsed.normalized_html

    @staticmethod
    def _to_read(page: ContentPage) -> ContentPageRead:
        return ContentPageRead(
            id=page.id,
            slug=page.slug,
            category_code=cast(ContentPageCategory, page.category_code),
            title=page.title,
            content_format=cast(ContentPageFormat, page.content_format),
            content_html=page.content_html,
            version=page.version,
            sort_order=page.sort_order,
            is_active=page.is_active,
            remark=page.remark,
            revision=page.revision,
            created_at=page.created_at,
            updated_at=page.updated_at,
        )

    @staticmethod
    def _to_list_item(page: ContentPage) -> ContentPageListItem:
        preview, _ = extract_block_preview(page.content_html)
        return ContentPageListItem(
            id=page.id,
            slug=page.slug,
            category_code=cast(ContentPageCategory, page.category_code),
            title=page.title,
            content_format=cast(ContentPageFormat, page.content_format),
            plain_text_preview=preview,
            version=page.version,
            sort_order=page.sort_order,
            is_active=page.is_active,
            remark=page.remark,
            revision=page.revision,
            created_at=page.created_at,
            updated_at=page.updated_at,
        )

    async def public_page(self, slug: str) -> PublicContentPageRead:
        normalized = slug.strip().lower()
        page = await self.repo.get_by_slug(normalized)
        if page is None or not page.is_active:
            raise AppException(status_code=404, code=ErrorCode.CONTENT_PAGE_NOT_FOUND, message="单页内容不存在或已停用")
        return PublicContentPageRead(
            id=page.id,
            slug=page.slug,
            category_code=cast(ContentPageCategory, page.category_code),
            title=page.title,
            content_format=cast(ContentPageFormat, page.content_format),
            content_html=strip_block_html_for_public(page.content_html),
            version=page.version,
            updated_at=page.updated_at,
        )

    async def public_pages(self, *, category_code: ContentPageCategory | None = None) -> list[PublicContentPageSummary]:
        rows = await self.repo.list_public(category_code=category_code)
        return [
            PublicContentPageSummary(
                id=item.id,
                slug=item.slug,
                category_code=cast(ContentPageCategory, item.category_code),
                title=item.title,
                version=item.version,
                sort_order=item.sort_order,
                updated_at=item.updated_at,
            )
            for item in rows
        ]

    async def admin_page_list(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        category_code: ContentPageCategory | None = None,
        is_active: bool | None = None,
    ) -> PageResult[ContentPageListItem]:
        rows, total = await self.repo.list_admin(
            page=page,
            page_size=page_size,
            search=search.strip() if search else None,
            category_code=category_code,
            is_active=is_active,
        )
        return PageResult.create(
            items=[self._to_list_item(item) for item in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def admin_page_detail(self, page_id: UUID) -> ContentPageRead:
        page = await self.repo.get(page_id)
        if page is None:
            raise AppException(status_code=404, code=ErrorCode.CONTENT_PAGE_NOT_FOUND, message="独立单页不存在")
        return self._to_read(page)

    async def create_page(self, payload: ContentPageCreate) -> ContentPageRead:
        normalized_html = self._sanitize_html(payload.content_html)
        if not payload.title:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="单页标题不能为空")
        target_id = new_uuid7()

        async def _op() -> ContentPageRead:
            existing = await self.repo.get_by_slug(payload.slug)
            if existing is not None:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.CONTENT_PAGE_SLUG_CONFLICT,
                    message="该单页路径别名已存在，请更换其他别名",
                )
            entity = ContentPage(
                id=target_id,
                slug=payload.slug,
                category_code=payload.category_code,
                title=payload.title,
                content_format=PAGE_HTML_FORMAT,
                content_html=normalized_html,
                version=1,
                sort_order=payload.sort_order,
                is_active=payload.is_active,
                remark=payload.remark,
                revision=1,
            )
            self.repo.add(entity)
            try:
                await self.session.flush()
            except IntegrityError as exc:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.CONTENT_PAGE_SLUG_CONFLICT,
                    message="该单页路径别名已存在，请更换其他别名",
                ) from exc
            await self.session.refresh(entity)
            return self._to_read(entity)

        return await self._write(
            action="content_page.create",
            permission=PermissionCode.PAGES_CREATE,
            target_type="content_page",
            target_id=target_id,
            changed_fields={
                "slug": payload.slug,
                "category_code": payload.category_code,
                "is_active": payload.is_active,
            },
            operation=_op,
        )

    async def update_page(self, page_id: UUID, payload: ContentPageUpdate) -> ContentPageRead:
        normalized_html = self._sanitize_html(payload.content_html)
        if not payload.title:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="单页标题不能为空")

        async def _op() -> ContentPageRead:
            entity = await self.repo.get(page_id, for_update=True)
            if entity is None:
                raise AppException(status_code=404, code=ErrorCode.CONTENT_PAGE_NOT_FOUND, message="独立单页不存在")
            if entity.revision != payload.revision:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.CONTENT_PAGE_REVISION_CONFLICT,
                    message="单页已被他人更新，请刷新后重试",
                )
            content_changed = entity.title != payload.title or entity.content_html != normalized_html
            entity.category_code = payload.category_code
            entity.title = payload.title
            entity.content_html = normalized_html
            entity.sort_order = payload.sort_order
            entity.is_active = payload.is_active
            entity.remark = payload.remark
            if content_changed:
                entity.version += 1
            entity.revision += 1
            await self.session.flush()
            await self.session.refresh(entity)
            return self._to_read(entity)

        return await self._write(
            action="content_page.update",
            permission=PermissionCode.PAGES_UPDATE,
            target_type="content_page",
            target_id=page_id,
            changed_fields={"category_code": payload.category_code, "is_active": payload.is_active},
            operation=_op,
        )

    async def set_pages_active_batch(self, payload: ActiveStatusBatch) -> BatchCompleted:
        ids = [item.id for item in payload.targets]
        revisions = {item.id: item.revision for item in payload.targets}

        async def _op() -> BatchCompleted:
            entities = await self.repo.get_many(ids, for_update=True)
            by_id = {item.id: item for item in entities}
            if len(by_id) != len(ids):
                raise AppException(
                    status_code=404, code=ErrorCode.CONTENT_PAGE_NOT_FOUND, message="部分单页不存在，请刷新"
                )
            for target_id in ids:
                entity = by_id[target_id]
                if entity.revision != revisions[target_id]:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.CONTENT_PAGE_REVISION_CONFLICT,
                        message="部分单页版本已变更，请刷新后重试",
                    )
            for target_id in ids:
                entity = by_id[target_id]
                entity.is_active = payload.is_active
                entity.revision += 1
            await self.session.flush()
            return BatchCompleted(completed_count=len(ids))

        return await self._write(
            action="content_page.status.batch",
            permission=PermissionCode.PAGES_UPDATE,
            target_type="content_page",
            target_id=None,
            changed_fields={"count": len(ids), "is_active": payload.is_active},
            operation=_op,
        )

    async def delete_pages_batch(self, payload: VersionedBatch) -> BatchCompleted:
        ids = [item.id for item in payload.targets]
        revisions = {item.id: item.revision for item in payload.targets}

        async def _op() -> BatchCompleted:
            entities = await self.repo.get_many(ids, for_update=True)
            by_id = {item.id: item for item in entities}
            if len(by_id) != len(ids):
                raise AppException(
                    status_code=404, code=ErrorCode.CONTENT_PAGE_NOT_FOUND, message="部分单页不存在，请刷新"
                )
            for target_id in ids:
                entity = by_id[target_id]
                if entity.revision != revisions[target_id]:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.CONTENT_PAGE_REVISION_CONFLICT,
                        message="部分单页版本已变更，请刷新后重试",
                    )
                if entity.slug in PROTECTED_SLUGS:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.STATE_CONFLICT,
                        message=f"系统核心协议单页 {entity.slug} 受保护，不可删除，请通过编辑更新内容",
                    )
            for target_id in ids:
                await self.repo.delete(by_id[target_id])
            await self.session.flush()
            return BatchCompleted(completed_count=len(ids))

        return await self._write(
            action="content_page.delete.batch",
            permission=PermissionCode.PAGES_DELETE,
            target_type="content_page",
            target_id=None,
            changed_fields={"count": len(ids)},
            operation=_op,
        )

    async def delete_page(self, page_id: UUID) -> None:
        async def _op() -> None:
            entity = await self.repo.get(page_id, for_update=True)
            if entity is None:
                raise AppException(status_code=404, code=ErrorCode.CONTENT_PAGE_NOT_FOUND, message="独立单页不存在")
            if entity.slug in PROTECTED_SLUGS:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.STATE_CONFLICT,
                    message=f"系统核心协议单页 {entity.slug} 受保护，不可删除，请通过编辑更新内容",
                )
            await self.repo.delete(entity)
            await self.session.flush()

        await self._write(
            action="content_page.delete",
            permission=PermissionCode.PAGES_DELETE,
            target_type="content_page",
            target_id=page_id,
            changed_fields={},
            operation=_op,
        )


__all__ = ["ContentPageService", "PAGE_HTML_FORMAT", "PROTECTED_SLUGS"]
