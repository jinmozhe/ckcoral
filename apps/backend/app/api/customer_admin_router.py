from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.customer_admin_dependencies import CustomerAdmin
from app.api.dependencies import require_admin_csrf, require_permission
from app.core.batch import BatchCompleted, VersionedBatch, VersionedTarget
from app.core.context import current_request_id
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.addresses import AddressRead, AddressUpdate
from app.domains.admin.permissions import PermissionCode
from app.services.customer_admin_schemas import AdminAddressCreate, AdminAddressRead, CustomerOverviewRead

router = APIRouter(tags=["平台用户服务"])


@router.get(
    "/admin/users/{user_id}/overview",
    response_model=ResponseModel[CustomerOverviewRead],
    dependencies=[Depends(require_permission(PermissionCode.USERS_READ))],
    summary="用户综合详情，会员资金与订单分区继续按各自读取权限裁剪",
)
async def overview(user_id: UUID, service: CustomerAdmin) -> ResponseModel[CustomerOverviewRead]:
    return success_response(data=await service.overview(user_id), request_id=current_request_id())


@router.get(
    "/admin/user-addresses",
    response_model=ResponseModel[PageResult[AdminAddressRead]],
    dependencies=[Depends(require_permission(PermissionCode.USER_ADDRESSES_READ))],
    summary="分页查询用户收货地址",
)
async def addresses(
    service: CustomerAdmin,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=100),
    province_code: str | None = Query(default=None, pattern=r"^[0-9]{6}$", description="按省份行政编码筛选"),
    city_code: str | None = Query(default=None, pattern=r"^[0-9]{6}$", description="按城市行政编码筛选"),
    district_code: str | None = Query(default=None, pattern=r"^[0-9]{6}$", description="按区县行政编码筛选"),
) -> ResponseModel[PageResult[AdminAddressRead]]:
    return success_response(
        data=await service.page(
            page,
            page_size,
            user_id,
            search,
            province_code=province_code,
            city_code=city_code,
            district_code=district_code,
        ),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/user-addresses",
    response_model=ResponseModel[AddressRead],
    status_code=201,
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.USER_ADDRESSES_CREATE))],
    summary="为用户新增收货地址",
)
async def create_address(data: AdminAddressCreate, service: CustomerAdmin) -> ResponseModel[AddressRead]:
    return success_response(data=await service.create(data), request_id=current_request_id())


@router.put(
    "/admin/user-addresses/{address_id}",
    response_model=ResponseModel[AddressRead],
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.USER_ADDRESSES_UPDATE))],
    summary="修改用户收货地址",
)
async def update_address(address_id: UUID, data: AddressUpdate, service: CustomerAdmin) -> ResponseModel[AddressRead]:
    return success_response(data=await service.update(address_id, data), request_id=current_request_id())


@router.delete(
    "/admin/user-addresses/{address_id}",
    response_model=ResponseModel[BatchCompleted],
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.USER_ADDRESSES_DELETE))],
    summary="永久删除指定版本收货地址，保留订单快照",
)
async def delete_address(
    address_id: UUID,
    service: CustomerAdmin,
    revision: int = Query(gt=0),
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.delete(VersionedBatch(targets=[VersionedTarget(id=address_id, revision=revision)])),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/user-addresses/delete/batch",
    response_model=ResponseModel[BatchCompleted],
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.USER_ADDRESSES_DELETE))],
    summary="原子批量删除用户收货地址",
)
async def delete_addresses(data: VersionedBatch, service: CustomerAdmin) -> ResponseModel[BatchCompleted]:
    return success_response(data=await service.delete(data), request_id=current_request_id())
