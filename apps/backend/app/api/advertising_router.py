"""广告分类与广告内容公开及管理端 HTTP 路由。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from app.api.advertising_dependencies import AdminAdvertising, OptionalConsumerIsMember, PublicAdvertising
from app.api.dependencies import require_admin_csrf, require_permission
from app.core.batch import ActiveStatusBatch, BatchCompleted, VersionedBatch
from app.core.context import current_request_id
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.services.advertising_schemas import (
    AdCategoryCreate,
    AdCategoryRead,
    AdCategoryUpdate,
    AdDeliveryStatus,
    AdInput,
    AdLinkType,
    AdRead,
    AdUpdate,
    PublicAdCategoryRead,
)

router = APIRouter(tags=["运营广告"])
Page = Annotated[int, Query(ge=1, description="页码，从一开始")]
PageSize = Annotated[int, Query(ge=1, le=100, description="每页数量")]


@router.get(
    "/ads/categories/{code}",
    response_model=ResponseModel[PublicAdCategoryRead],
    summary="按编码获取公开广告分类及有效广告列表",
)
async def public_ad_category(
    code: Annotated[str, Path(min_length=2, max_length=64, description="广告分类调用编码，如 home、mine")],
    service: PublicAdvertising,
    is_member: OptionalConsumerIsMember,
) -> ResponseModel[PublicAdCategoryRead]:
    return success_response(
        data=await service.public_category(code, is_member=is_member),
        request_id=current_request_id(),
    )


@router.get(
    "/ads/categories",
    response_model=ResponseModel[list[PublicAdCategoryRead]],
    summary="按多个编码批量获取公开广告列表",
)
async def public_ad_categories(
    codes: Annotated[str, Query(min_length=2, max_length=640, description="逗号分隔的广告分类编码列表，最多 10 个")],
    service: PublicAdvertising,
    is_member: OptionalConsumerIsMember,
) -> ResponseModel[list[PublicAdCategoryRead]]:
    parsed = [item.strip().lower() for item in codes.split(",") if item.strip()]
    unique_codes = list(dict.fromkeys(parsed))
    if not unique_codes or len(unique_codes) > 10:
        raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="请传入 1 至 10 个广告分类编码")
    return success_response(
        data=await service.public_categories(unique_codes, is_member=is_member),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/ad-categories",
    response_model=ResponseModel[PageResult[AdCategoryRead]],
    summary="分页查看广告分类",
    dependencies=[Depends(require_permission(PermissionCode.ADS_READ))],
)
async def admin_ad_categories(
    service: AdminAdvertising,
    page: Page = 1,
    page_size: PageSize = 20,
    search: Annotated[str | None, Query(max_length=100, description="按分类名称或编码模糊搜索")] = None,
    is_active: Annotated[bool | None, Query(description="按启用状态筛选")] = None,
) -> ResponseModel[PageResult[AdCategoryRead]]:
    return success_response(
        data=await service.admin_category_page(page=page, page_size=page_size, search=search, is_active=is_active),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/ad-categories/all",
    response_model=ResponseModel[list[AdCategoryRead]],
    summary="获取全部广告分类选项列表",
    dependencies=[Depends(require_permission(PermissionCode.ADS_READ))],
)
async def admin_all_ad_categories(service: AdminAdvertising) -> ResponseModel[list[AdCategoryRead]]:
    return success_response(data=await service.admin_all_categories(), request_id=current_request_id())


@router.post(
    "/admin/ad-categories",
    response_model=ResponseModel[AdCategoryRead],
    status_code=201,
    summary="创建广告分类",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_CREATE))],
)
async def create_ad_category(payload: AdCategoryCreate, service: AdminAdvertising) -> ResponseModel[AdCategoryRead]:
    return success_response(data=await service.create_category(payload), request_id=current_request_id())


@router.put(
    "/admin/ad-categories/{category_id}",
    response_model=ResponseModel[AdCategoryRead],
    summary="修改广告分类",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_UPDATE))],
)
async def update_ad_category(
    category_id: UUID, payload: AdCategoryUpdate, service: AdminAdvertising
) -> ResponseModel[AdCategoryRead]:
    return success_response(
        data=await service.update_category(category_id, payload),
        request_id=current_request_id(),
    )


@router.patch(
    "/admin/ad-categories/status/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量启停广告分类",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_UPDATE))],
)
async def ad_categories_status_batch(
    payload: ActiveStatusBatch, service: AdminAdvertising
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.set_categories_active_batch(payload),
        request_id=current_request_id(),
    )


@router.delete(
    "/admin/ad-categories/{category_id}",
    response_model=ResponseModel[None],
    summary="删除无下属广告的空广告分类",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_DELETE))],
)
async def delete_ad_category(category_id: UUID, service: AdminAdvertising) -> ResponseModel[None]:
    await service.delete_category(category_id)
    return success_response(data=None, request_id=current_request_id())


@router.get(
    "/admin/ads",
    response_model=ResponseModel[PageResult[AdRead]],
    summary="分页查看广告列表",
    dependencies=[Depends(require_permission(PermissionCode.ADS_READ))],
)
async def admin_ads(
    service: AdminAdvertising,
    page: Page = 1,
    page_size: PageSize = 20,
    category_id: Annotated[UUID | None, Query(description="按所属广告分类筛选")] = None,
    delivery_status: Annotated[AdDeliveryStatus | None, Query(description="按派生运行状态筛选")] = None,
    link_type: Annotated[AdLinkType | None, Query(description="按跳转类型筛选")] = None,
    search: Annotated[str | None, Query(max_length=120, description="按标题、副标题或备注模糊搜索")] = None,
) -> ResponseModel[PageResult[AdRead]]:
    return success_response(
        data=await service.admin_ad_page(
            page=page,
            page_size=page_size,
            category_id=category_id,
            delivery_status=delivery_status,
            link_type=link_type,
            search=search,
        ),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/ads/{ad_id}",
    response_model=ResponseModel[AdRead],
    summary="查看广告详情",
    dependencies=[Depends(require_permission(PermissionCode.ADS_READ))],
)
async def admin_ad_detail(ad_id: UUID, service: AdminAdvertising) -> ResponseModel[AdRead]:
    return success_response(data=await service.admin_ad_detail(ad_id), request_id=current_request_id())


@router.post(
    "/admin/ads",
    response_model=ResponseModel[AdRead],
    status_code=201,
    summary="创建广告",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_CREATE))],
)
async def create_ad(payload: AdInput, service: AdminAdvertising) -> ResponseModel[AdRead]:
    return success_response(data=await service.create_ad(payload), request_id=current_request_id())


@router.put(
    "/admin/ads/{ad_id}",
    response_model=ResponseModel[AdRead],
    summary="修改广告",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_UPDATE))],
)
async def update_ad(ad_id: UUID, payload: AdUpdate, service: AdminAdvertising) -> ResponseModel[AdRead]:
    return success_response(data=await service.update_ad(ad_id, payload), request_id=current_request_id())


@router.patch(
    "/admin/ads/status/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量启停广告",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_UPDATE))],
)
async def ads_status_batch(payload: ActiveStatusBatch, service: AdminAdvertising) -> ResponseModel[BatchCompleted]:
    return success_response(data=await service.set_ads_active_batch(payload), request_id=current_request_id())


@router.post(
    "/admin/ads/delete/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="原子批量删除广告",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_DELETE))],
)
async def ads_delete_batch(payload: VersionedBatch, service: AdminAdvertising) -> ResponseModel[BatchCompleted]:
    return success_response(data=await service.delete_ads_batch(payload), request_id=current_request_id())


@router.delete(
    "/admin/ads/{ad_id}",
    response_model=ResponseModel[None],
    summary="删除单条广告",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ADS_DELETE))],
)
async def delete_ad(ad_id: UUID, service: AdminAdvertising) -> ResponseModel[None]:
    await service.delete_ad(ad_id)
    return success_response(data=None, request_id=current_request_id())


__all__ = ["router"]
