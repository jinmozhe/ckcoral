"""独立单页与协议内容（content_pages）公开及管理端 HTTP 路由。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from app.api.content_page_dependencies import AdminContentPage, PublicContentPage
from app.api.dependencies import require_admin_csrf, require_permission
from app.core.batch import ActiveStatusBatch, BatchCompleted, VersionedBatch
from app.core.context import current_request_id
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.services.content_page_schemas import (
    ContentPageCategory,
    ContentPageCreate,
    ContentPageListItem,
    ContentPageRead,
    ContentPageUpdate,
    PublicContentPageRead,
    PublicContentPageSummary,
)

router = APIRouter(tags=["独立单页"])
Page = Annotated[int, Query(ge=1, description="页码，从一开始")]
PageSize = Annotated[int, Query(ge=1, le=100, description="每页数量")]


@router.get(
    "/pages/{slug}",
    response_model=ResponseModel[PublicContentPageRead],
    summary="按路径别名获取公开独立单页",
)
async def public_content_page(
    slug: Annotated[str, Path(min_length=2, max_length=64, description="独立单页唯一路径别名，如 term")],
    service: PublicContentPage,
) -> ResponseModel[PublicContentPageRead]:
    return success_response(
        data=await service.public_page(slug),
        request_id=current_request_id(),
    )


@router.get(
    "/pages",
    response_model=ResponseModel[list[PublicContentPageSummary]],
    summary="列出全部已启用的公开独立单页摘要",
)
async def public_content_pages(
    service: PublicContentPage,
    category_code: Annotated[ContentPageCategory | None, Query(description="按单页分类筛选")] = None,
) -> ResponseModel[list[PublicContentPageSummary]]:
    return success_response(
        data=await service.public_pages(category_code=category_code),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/pages",
    response_model=ResponseModel[PageResult[ContentPageListItem]],
    summary="分页查看独立单页列表",
    dependencies=[Depends(require_permission(PermissionCode.PAGES_READ))],
)
async def admin_content_pages(
    service: AdminContentPage,
    page: Page = 1,
    page_size: PageSize = 20,
    search: Annotated[str | None, Query(max_length=120, description="按路径别名、标题或备注模糊搜索")] = None,
    category_code: Annotated[ContentPageCategory | None, Query(description="按分类筛选")] = None,
    is_active: Annotated[bool | None, Query(description="按启用状态筛选")] = None,
) -> ResponseModel[PageResult[ContentPageListItem]]:
    return success_response(
        data=await service.admin_page_list(
            page=page,
            page_size=page_size,
            search=search,
            category_code=category_code,
            is_active=is_active,
        ),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/pages/{page_id}",
    response_model=ResponseModel[ContentPageRead],
    summary="查看独立单页详情",
    dependencies=[Depends(require_permission(PermissionCode.PAGES_READ))],
)
async def admin_content_page_detail(
    page_id: UUID,
    service: AdminContentPage,
) -> ResponseModel[ContentPageRead]:
    return success_response(
        data=await service.admin_page_detail(page_id),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/pages",
    response_model=ResponseModel[ContentPageRead],
    status_code=201,
    summary="创建独立单页",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PAGES_CREATE))],
)
async def create_content_page(
    payload: ContentPageCreate,
    service: AdminContentPage,
) -> ResponseModel[ContentPageRead]:
    return success_response(
        data=await service.create_page(payload),
        request_id=current_request_id(),
    )


@router.put(
    "/admin/pages/{page_id}",
    response_model=ResponseModel[ContentPageRead],
    summary="修改独立单页",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PAGES_UPDATE))],
)
async def update_content_page(
    page_id: UUID,
    payload: ContentPageUpdate,
    service: AdminContentPage,
) -> ResponseModel[ContentPageRead]:
    return success_response(
        data=await service.update_page(page_id, payload),
        request_id=current_request_id(),
    )


@router.patch(
    "/admin/pages/status/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量启停独立单页",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PAGES_UPDATE))],
)
async def content_pages_status_batch(
    payload: ActiveStatusBatch,
    service: AdminContentPage,
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.set_pages_active_batch(payload),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/pages/delete/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量删除独立单页",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PAGES_DELETE))],
)
async def content_pages_delete_batch(
    payload: VersionedBatch,
    service: AdminContentPage,
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.delete_pages_batch(payload),
        request_id=current_request_id(),
    )


@router.delete(
    "/admin/pages/{page_id}",
    response_model=ResponseModel[None],
    summary="删除单条独立单页",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PAGES_DELETE))],
)
async def delete_content_page(
    page_id: UUID,
    service: AdminContentPage,
) -> ResponseModel[None]:
    await service.delete_page(page_id)
    return success_response(data=None, request_id=current_request_id())


__all__ = ["router"]
