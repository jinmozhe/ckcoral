"""CK Coral 阶段 4 路由：Excel 商品两阶段导入、订单防错列导出回导、新单提醒与直购销量看板。"""

from __future__ import annotations

from datetime import date
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile

from app.api.dependencies import require_admin_csrf, require_permission
from app.api.direct_excel_dependencies import AdminDirectExcelOps
from app.core.context import current_request_id
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.services.direct_commerce_schemas import DirectOrderStatus
from app.services.direct_excel_schemas import (
    DirectOrderMarkReadOut,
    DirectOrderNoticeCountRead,
    DirectSalesDashboardRead,
    ExcelBatchCommitOut,
    ExcelBatchHistoryRead,
    ExcelBatchKind,
    GoodsExcelPreviewRead,
    OrderExcelPreviewRead,
    SalesGranularity,
)

router = APIRouter(tags=["直购 Excel 批量作业与看板"])
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "/admin/direct/excel/goods/preview",
    response_model=ResponseModel[GoodsExcelPreviewRead],
    summary="预检直购商品 Excel 文件（不写商品表，保留名称中间空格并过滤空相册）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PRODUCTS_IMPORT))],
)
async def preview_goods_excel(
    file: Annotated[UploadFile, File(description="商品导入 .xlsx 表格")],
    service: AdminDirectExcelOps,
    batch_code: Annotated[str | None, Form(max_length=64, description="默认备货批次号")] = None,
) -> ResponseModel[GoodsExcelPreviewRead]:
    raw = await file.read()
    return success_response(
        data=await service.preview_goods_import(
            filename=file.filename or "goods.xlsx",
            file_bytes=raw,
            default_batch_code=batch_code,
        ),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/direct/excel/goods/{batch_id}/commit",
    response_model=ResponseModel[ExcelBatchCommitOut],
    summary="确认提交商品 Excel 导入批次（批量创建未封存下架直购商品与库存）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.PRODUCTS_IMPORT))],
)
async def commit_goods_excel(
    batch_id: UUID,
    service: AdminDirectExcelOps,
) -> ResponseModel[ExcelBatchCommitOut]:
    return success_response(
        data=await service.commit_goods_import(batch_id),
        request_id=current_request_id(),
        message="商品表格导入已执行完成",
    )


@router.get(
    "/admin/direct/excel/orders/export",
    summary="按当前筛选全量导出直购订单真实 .xlsx（文本防前导零丢失，带明确表头）",
    dependencies=[Depends(require_permission(PermissionCode.ORDERS_EXPORT))],
)
async def export_orders_excel(
    service: AdminDirectExcelOps,
    status: Annotated[DirectOrderStatus | None, Query()] = None,
    keyword: Annotated[str | None, Query(max_length=120)] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    tz_offset_minutes: Annotated[int, Query(ge=-720, le=840)] = 480,
) -> Response:
    filename, content = await service.export_orders_xlsx(
        status=status,
        keyword=keyword,
        start_date=start_date,
        end_date=end_date,
        tz_offset_minutes=tz_offset_minutes,
    )
    encoded_name = quote(filename)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{encoded_name}",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/admin/direct/excel/orders/preview",
    response_model=ResponseModel[OrderExcelPreviewRead],
    summary="预检直购订单防错列回导表格（按表头名称兼容 9/10 列，不修改订单）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_IMPORT))],
)
async def preview_orders_excel(
    file: Annotated[UploadFile, File(description="订单回导 .xlsx 表格")],
    service: AdminDirectExcelOps,
) -> ResponseModel[OrderExcelPreviewRead]:
    raw = await file.read()
    return success_response(
        data=await service.preview_orders_import(
            filename=file.filename or "orders.xlsx",
            file_bytes=raw,
        ),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/direct/excel/orders/{batch_id}/commit",
    response_model=ResponseModel[ExcelBatchCommitOut],
    summary="确认提交订单回导批次（复用唯一当面成交与客服取消核心引擎）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_IMPORT))],
)
async def commit_orders_excel(
    batch_id: UUID,
    service: AdminDirectExcelOps,
) -> ResponseModel[ExcelBatchCommitOut]:
    return success_response(
        data=await service.commit_orders_import(batch_id),
        request_id=current_request_id(),
        message="订单回导批次已执行完成",
    )


@router.get(
    "/admin/direct/excel/batches",
    response_model=ResponseModel[PageResult[ExcelBatchHistoryRead]],
    summary="分页查询 Excel 导入与回导审计批次记录",
    dependencies=[Depends(require_permission(PermissionCode.ORDERS_READ))],
)
async def list_excel_batches(
    service: AdminDirectExcelOps,
    kind: Annotated[ExcelBatchKind | None, Query()] = None,
    page: Page = 1,
    page_size: PageSize = 20,
) -> ResponseModel[PageResult[ExcelBatchHistoryRead]]:
    return success_response(
        data=await service.list_batches(kind=kind, page=page, page_size=page_size),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/direct/orders/new-count",
    response_model=ResponseModel[DirectOrderNoticeCountRead],
    summary="按当前管理员个人已读游标统计待处理新直购单数",
    dependencies=[Depends(require_permission(PermissionCode.ORDERS_READ))],
)
async def get_direct_order_new_count(
    service: AdminDirectExcelOps,
) -> ResponseModel[DirectOrderNoticeCountRead]:
    return success_response(
        data=await service.get_new_order_notice(),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/direct/orders/mark-read",
    response_model=ResponseModel[DirectOrderMarkReadOut],
    summary="推进当前管理员个人直购新单已读游标",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.ORDERS_READ))],
)
async def mark_direct_orders_read(
    service: AdminDirectExcelOps,
) -> ResponseModel[DirectOrderMarkReadOut]:
    return success_response(
        data=await service.mark_orders_read(),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/direct/dashboard/sales",
    response_model=ResponseModel[DirectSalesDashboardRead],
    summary="按日或按周查看直购销量趋势（严格区分已成交、待交易并排除取消单）",
    dependencies=[Depends(require_permission(PermissionCode.DASHBOARD_DIRECT_READ))],
)
async def get_direct_sales_dashboard(
    service: AdminDirectExcelOps,
    granularity: Annotated[SalesGranularity, Query()] = "day",
    days: Annotated[int, Query(ge=7, le=90)] = 30,
    tz_offset_minutes: Annotated[int, Query(ge=-720, le=840)] = 480,
) -> ResponseModel[DirectSalesDashboardRead]:
    return success_response(
        data=await service.direct_sales_dashboard(
            granularity=granularity,
            days=days,
            tz_offset_minutes=tz_offset_minutes,
        ),
        request_id=current_request_id(),
    )


__all__ = ["router"]
