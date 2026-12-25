"""内容碎片（block）公开及管理端 HTTP 路由。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from app.api.content_block_dependencies import AdminContentBlock, PublicContentBlock
from app.api.dependencies import require_admin_csrf, require_permission
from app.core.batch import ActiveStatusBatch, BatchCompleted, VersionedBatch
from app.core.context import current_request_id
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.services.content_block_schemas import (
    ContentBlockCreate,
    ContentBlockDeliveryStatus,
    ContentBlockListItem,
    ContentBlockRead,
    ContentBlockUpdate,
    PublicContentBlockRead,
)

router = APIRouter(tags=["内容碎片"])
Page = Annotated[int, Query(ge=1, description="页码，从一开始")]
PageSize = Annotated[int, Query(ge=1, le=100, description="每页数量")]


@router.get(
    "/blocks/{code}",
    response_model=ResponseModel[PublicContentBlockRead],
    summary="按全站唯一编码获取公开内容碎片",
)
async def public_content_block(
    code: Annotated[str, Path(min_length=2, max_length=64, description="内容碎片全站唯一调用编码")],
    service: PublicContentBlock,
) -> ResponseModel[PublicContentBlockRead]:
    return success_response(
        data=await service.public_block(code),
        request_id=current_request_id(),
    )


@router.get(
    "/blocks",
    response_model=ResponseModel[list[PublicContentBlockRead]],
    summary="按多个编码批量获取公开内容碎片",
)
async def public_content_blocks(
    codes: Annotated[str, Query(min_length=2, max_length=1280, description="逗号分隔的内容碎片编码列表，最多 20 个")],
    service: PublicContentBlock,
) -> ResponseModel[list[PublicContentBlockRead]]:
    parsed = [item.strip().lower() for item in codes.split(",") if item.strip()]
    unique_codes = list(dict.fromkeys(parsed))
    if not unique_codes or len(unique_codes) > 20:
        raise AppException(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="请传入 1 至 20 个内容碎片编码",
        )
    return success_response(
        data=await service.public_blocks(unique_codes),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/blocks",
    response_model=ResponseModel[PageResult[ContentBlockListItem]],
    summary="分页查看内容碎片列表",
    dependencies=[Depends(require_permission(PermissionCode.BLOCKS_READ))],
)
async def admin_content_blocks(
    service: AdminContentBlock,
    page: Page = 1,
    page_size: PageSize = 20,
    search: Annotated[str | None, Query(max_length=120, description="按编码、名称、说明或备注模糊搜索")] = None,
    delivery_status: Annotated[ContentBlockDeliveryStatus | None, Query(description="按派生运行状态筛选")] = None,
) -> ResponseModel[PageResult[ContentBlockListItem]]:
    return success_response(
        data=await service.admin_block_page(
            page=page,
            page_size=page_size,
            search=search,
            delivery_status=delivery_status,
        ),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/blocks/{block_id}",
    response_model=ResponseModel[ContentBlockRead],
    summary="查看内容碎片详情",
    dependencies=[Depends(require_permission(PermissionCode.BLOCKS_READ))],
)
async def admin_content_block_detail(
    block_id: UUID,
    service: AdminContentBlock,
) -> ResponseModel[ContentBlockRead]:
    return success_response(
        data=await service.admin_block_detail(block_id),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/blocks",
    response_model=ResponseModel[ContentBlockRead],
    status_code=201,
    summary="创建内容碎片",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.BLOCKS_CREATE))],
)
async def create_content_block(
    payload: ContentBlockCreate,
    service: AdminContentBlock,
) -> ResponseModel[ContentBlockRead]:
    return success_response(
        data=await service.create_block(payload),
        request_id=current_request_id(),
    )


@router.put(
    "/admin/blocks/{block_id}",
    response_model=ResponseModel[ContentBlockRead],
    summary="修改内容碎片",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.BLOCKS_UPDATE))],
)
async def update_content_block(
    block_id: UUID,
    payload: ContentBlockUpdate,
    service: AdminContentBlock,
) -> ResponseModel[ContentBlockRead]:
    return success_response(
        data=await service.update_block(block_id, payload),
        request_id=current_request_id(),
    )


@router.patch(
    "/admin/blocks/status/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量启停内容碎片",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.BLOCKS_UPDATE))],
)
async def content_blocks_status_batch(
    payload: ActiveStatusBatch,
    service: AdminContentBlock,
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.set_blocks_active_batch(payload),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/blocks/delete/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量删除内容碎片",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.BLOCKS_DELETE))],
)
async def content_blocks_delete_batch(
    payload: VersionedBatch,
    service: AdminContentBlock,
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.delete_blocks_batch(payload),
        request_id=current_request_id(),
    )


@router.delete(
    "/admin/blocks/{block_id}",
    response_model=ResponseModel[None],
    summary="删除单条内容碎片",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.BLOCKS_DELETE))],
)
async def delete_content_block(
    block_id: UUID,
    service: AdminContentBlock,
) -> ResponseModel[None]:
    await service.delete_block(block_id)
    return success_response(data=None, request_id=current_request_id())


__all__ = ["router"]
