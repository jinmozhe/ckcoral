"""CK Coral 单件直购、视频展示、批次封存与当面交收 HTTP 路由。"""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    UserPrincipal,
    require_admin_csrf,
    require_permission,
    require_web_csrf_pair,
    require_web_origin,
)
from app.api.direct_commerce_dependencies import AdminDirectCommerce, PublicDirectCommerce
from app.core.context import current_request_id
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.services.direct_commerce_schemas import (
    AdminDirectOrderFilters,
    AdminDirectOrderPage,
    BatchSealIn,
    BatchSealOut,
    CategoryPointsRatioRead,
    CategoryPointsRatioUpdateIn,
    DirectOrderActionIn,
    DirectOrderBatchActionIn,
    DirectOrderBatchItemResult,
    DirectOrderBatchResult,
    DirectOrderCreateIn,
    DirectOrderDetailRead,
    DirectOrderRead,
    DirectOrderRemarkIn,
    DirectOrderStatus,
    DirectProductCardRead,
    DirectProductDetailRead,
    DirectProductMetaUpdateIn,
    OpenSaleExecuteIn,
    OpenSaleExecuteOut,
    OpenSalePreviewRead,
)

router = APIRouter(tags=["单件直购与当面交收"])
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "/direct/products",
    response_model=ResponseModel[PageResult[DirectProductCardRead]],
    summary="分页查询在售直购商品（支持货号/名称检索与主/扩展分类合并去重）",
)
async def list_public_direct_products(
    service: PublicDirectCommerce,
    page: Page = 1,
    page_size: PageSize = 15,
    category_id: Annotated[UUID | None, Query(description="分类 ID，自动展开后代并合并扩展分类")] = None,
    search: Annotated[str | None, Query(max_length=120, description="按商品名称或货号模糊搜索")] = None,
) -> ResponseModel[PageResult[DirectProductCardRead]]:
    return success_response(
        data=await service.public_product_page(
            page=page,
            page_size=page_size,
            category_id=category_id,
            search=search,
        ),
        request_id=current_request_id(),
    )


@router.get(
    "/direct/products/{product_id}",
    response_model=ResponseModel[DirectProductDetailRead],
    summary="获取直购商品详情弹窗数据（含视频、相册与港币售价，只读不占用）",
)
async def public_direct_product_detail(
    product_id: UUID,
    service: PublicDirectCommerce,
) -> ResponseModel[DirectProductDetailRead]:
    return success_response(
        data=await service.public_product_detail(product_id),
        request_id=current_request_id(),
    )


@router.post(
    "/direct/orders",
    response_model=ResponseModel[DirectOrderRead],
    status_code=201,
    dependencies=[Depends(require_web_origin), Depends(require_web_csrf_pair)],
    summary="会员确认直购下单（支持单件直购自动下架与正常物品按数量扣库存）",
)
async def create_direct_order(
    payload: DirectOrderCreateIn,
    current: UserPrincipal,
    service: PublicDirectCommerce,
) -> ResponseModel[DirectOrderRead]:
    return success_response(
        data=await service.create_direct_order(user_id=current.user.id, payload=payload),
        request_id=current_request_id(),
        message="直购下单成功，请联系 CK 客服安排当面交收",
    )


@router.get(
    "/direct/orders/me",
    response_model=ResponseModel[PageResult[DirectOrderRead]],
    summary="分页查询本人直购订单",
)
async def my_direct_orders(
    current: UserPrincipal,
    service: PublicDirectCommerce,
    page: Page = 1,
    page_size: PageSize = 20,
    status: Annotated[DirectOrderStatus | None, Query(description="按订单状态筛选")] = None,
) -> ResponseModel[PageResult[DirectOrderRead]]:
    return success_response(
        data=await service.my_direct_orders(user_id=current.user.id, page=page, page_size=page_size, status=status),
        request_id=current_request_id(),
    )


@router.get(
    "/direct/orders/me/{order_id}",
    response_model=ResponseModel[DirectOrderDetailRead],
    summary="查询本人直购订单快照详情与状态历史",
)
async def my_direct_order_detail(
    order_id: UUID,
    current: UserPrincipal,
    service: PublicDirectCommerce,
) -> ResponseModel[DirectOrderDetailRead]:
    return success_response(
        data=await service.my_direct_order_detail(user_id=current.user.id, order_id=order_id),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/direct/products",
    response_model=ResponseModel[PageResult[DirectProductCardRead]],
    summary="管理端分页查询直购商品及四态封存状态",
    dependencies=[Depends(require_permission(PermissionCode.PRODUCTS_READ))],
)
async def admin_list_direct_products(
    service: AdminDirectCommerce,
    page: Page = 1,
    page_size: PageSize = 20,
    category_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> ResponseModel[PageResult[DirectProductCardRead]]:
    return success_response(
        data=await service.public_product_page(
            page=page,
            page_size=page_size,
            category_id=category_id,
            search=search,
            include_unavailable=True,
        ),
        request_id=current_request_id(),
    )


@router.put(
    "/admin/direct/products/{product_id}/meta",
    response_model=ResponseModel[DirectProductDetailRead],
    summary="维护直购商品货号、视频资产、扩展分类与批次封存态",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PRODUCTS_UPDATE))],
)
async def admin_update_product_direct_meta(
    product_id: UUID,
    payload: DirectProductMetaUpdateIn,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectProductDetailRead]:
    return success_response(
        data=await service.update_product_direct_meta(product_id, payload),
        request_id=current_request_id(),
    )


@router.put(
    "/admin/direct/categories/{category_id}/points-ratio",
    response_model=ResponseModel[CategoryPointsRatioRead],
    summary="设置商品分类成交现金换积分比率与路径别名",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PRODUCT_CATEGORIES_UPDATE))],
)
async def admin_update_category_points_ratio(
    category_id: UUID,
    payload: CategoryPointsRatioUpdateIn,
    service: AdminDirectCommerce,
) -> ResponseModel[CategoryPointsRatioRead]:
    return success_response(
        data=await service.update_category_points_ratio(category_id, payload),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/direct/products/seal-batch",
    response_model=ResponseModel[BatchSealOut],
    summary="一键封存旧批直购商品（下架并锁定封存标记）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PRODUCTS_BATCH_SEAL))],
)
async def admin_seal_batch(
    payload: BatchSealIn,
    service: AdminDirectCommerce,
) -> ResponseModel[BatchSealOut]:
    return success_response(data=await service.seal_batch(payload), request_id=current_request_id())


@router.get(
    "/admin/direct/products/open-sale-preview",
    response_model=ResponseModel[OpenSalePreviewRead],
    summary="预览本批一键开售影响数量（自动排除封存、占用与已售终态）",
    dependencies=[Depends(require_permission(PermissionCode.PRODUCTS_READ))],
)
async def admin_open_sale_preview(
    service: AdminDirectCommerce,
    batch_code: Annotated[str | None, Query(max_length=64)] = None,
) -> ResponseModel[OpenSalePreviewRead]:
    return success_response(
        data=await service.open_sale_preview(batch_code=batch_code),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/direct/products/open-sale",
    response_model=ResponseModel[OpenSaleExecuteOut],
    summary="执行本批直购商品一键开售上架",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PRODUCTS_BATCH_SEAL))],
)
async def admin_open_sale(
    payload: OpenSaleExecuteIn,
    service: AdminDirectCommerce,
) -> ResponseModel[OpenSaleExecuteOut]:
    return success_response(data=await service.open_sale(payload), request_id=current_request_id())


@router.get(
    "/admin/direct/orders",
    response_model=ResponseModel[AdminDirectOrderPage],
    summary="直购订单工作台分页查询与全量汇总",
    dependencies=[Depends(require_permission(PermissionCode.ORDERS_READ))],
)
async def admin_direct_orders(
    service: AdminDirectCommerce,
    page: Page = 1,
    page_size: PageSize = 20,
    status: Annotated[DirectOrderStatus | None, Query()] = None,
    keyword: Annotated[str | None, Query(max_length=120)] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    tz_offset_minutes: Annotated[int, Query(ge=-720, le=840)] = 480,
) -> ResponseModel[AdminDirectOrderPage]:
    return success_response(
        data=await service.admin_order_page(
            AdminDirectOrderFilters(
                page=page,
                page_size=page_size,
                status=status,
                keyword=keyword,
                start_date=start_date,
                end_date=end_date,
                tz_offset_minutes=tz_offset_minutes,
            )
        ),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/direct/orders/{order_id}",
    response_model=ResponseModel[DirectOrderDetailRead],
    summary="查看直购订单详情与操作日志",
    dependencies=[Depends(require_permission(PermissionCode.ORDERS_READ))],
)
async def admin_direct_order_detail(
    order_id: UUID,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectOrderDetailRead]:
    return success_response(data=await service.admin_order_detail(order_id), request_id=current_request_id())


@router.patch(
    "/admin/direct/orders/{order_id}/remark",
    response_model=ResponseModel[DirectOrderRead],
    summary="保存直购订单运营备注（不修改金额或状态）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_REMARK))],
)
async def admin_direct_order_remark(
    order_id: UUID,
    payload: DirectOrderRemarkIn,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectOrderRead]:
    return success_response(data=await service.admin_update_remark(order_id, payload), request_id=current_request_id())


@router.post(
    "/admin/direct/orders/{order_id}/complete",
    response_model=ResponseModel[DirectOrderBatchItemResult],
    summary="单笔确认直购订单线下当面交收完成",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_DIRECT_COMPLETE))],
)
async def admin_complete_direct_order(
    order_id: UUID,
    payload: DirectOrderActionIn,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectOrderBatchItemResult]:
    return success_response(
        data=await service.admin_complete_single(order_id, payload), request_id=current_request_id()
    )


@router.post(
    "/admin/direct/orders/complete/batch",
    response_model=ResponseModel[DirectOrderBatchResult],
    summary="批量确认直购订单线下当面交收完成",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_DIRECT_COMPLETE))],
)
async def admin_complete_direct_orders_batch(
    payload: DirectOrderBatchActionIn,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectOrderBatchResult]:
    return success_response(data=await service.admin_complete_batch(payload), request_id=current_request_id())


@router.post(
    "/admin/direct/orders/{order_id}/cancel",
    response_model=ResponseModel[DirectOrderBatchItemResult],
    summary="客服单笔取消待交易直购订单（返还积分并按封存态决定是否恢复上架）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_DIRECT_CANCEL))],
)
async def admin_cancel_direct_order(
    order_id: UUID,
    payload: DirectOrderActionIn,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectOrderBatchItemResult]:
    return success_response(data=await service.admin_cancel_single(order_id, payload), request_id=current_request_id())


@router.post(
    "/admin/direct/orders/cancel/batch",
    response_model=ResponseModel[DirectOrderBatchResult],
    summary="客服批量取消待交易直购订单",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_DIRECT_CANCEL))],
)
async def admin_cancel_direct_orders_batch(
    payload: DirectOrderBatchActionIn,
    service: AdminDirectCommerce,
) -> ResponseModel[DirectOrderBatchResult]:
    return success_response(data=await service.admin_cancel_batch(payload), request_id=current_request_id())


__all__ = ["router"]
