"""CK Coral 阶段 3 路由：会员直购摘要、积分规则配置与客服人工调分。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    UserPrincipal,
    require_admin_csrf,
    require_permission,
)
from app.api.member_engagement_dependencies import AdminMemberEngagement, PublicMemberEngagement
from app.core.context import current_request_id
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.services.member_engagement_schemas import (
    ManualPointsAdjustIn,
    ManualPointsAdjustOut,
    MemberDirectSummaryRead,
    MemberPointsLedgerRead,
    PointsRuleCreateIn,
    PointsRuleRead,
    PointsRuleUpdateIn,
)

router = APIRouter(tags=["积分规则与会员直购"])
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "/direct/me/summary",
    response_model=ResponseModel[MemberDirectSummaryRead],
    summary="获取当前会员直购摘要、等级进度与待交易单汇总",
)
async def get_member_direct_summary(
    current: UserPrincipal,
    service: PublicMemberEngagement,
) -> ResponseModel[MemberDirectSummaryRead]:
    return success_response(
        data=await service.member_direct_summary(user_id=current.user.id),
        request_id=current_request_id(),
    )


@router.get(
    "/direct/me/points/ledgers",
    response_model=ResponseModel[PageResult[MemberPointsLedgerRead]],
    summary="分页查询本人不可变积分流水（屏蔽后台内部备注）",
)
async def list_member_points_ledgers(
    current: UserPrincipal,
    service: PublicMemberEngagement,
    page: Page = 1,
    page_size: PageSize = 20,
) -> ResponseModel[PageResult[MemberPointsLedgerRead]]:
    return success_response(
        data=await service.member_points_ledgers(user_id=current.user.id, page=page, page_size=page_size),
        request_id=current_request_id(),
    )


@router.get(
    "/admin/points-rules",
    response_model=ResponseModel[PageResult[PointsRuleRead]],
    summary="管理端分页查询积分业务规则",
    dependencies=[Depends(require_permission(PermissionCode.POINTS_RULES_READ))],
)
async def admin_list_points_rules(
    service: AdminMemberEngagement,
    page: Page = 1,
    page_size: PageSize = 50,
) -> ResponseModel[PageResult[PointsRuleRead]]:
    return success_response(
        data=await service.list_points_rules(page=page, page_size=page_size),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/points-rules",
    response_model=ResponseModel[PointsRuleRead],
    status_code=201,
    summary="管理端创建积分业务规则",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.POINTS_RULES_UPDATE))],
)
async def admin_create_points_rule(
    payload: PointsRuleCreateIn,
    service: AdminMemberEngagement,
) -> ResponseModel[PointsRuleRead]:
    return success_response(
        data=await service.create_points_rule(payload),
        request_id=current_request_id(),
        message="积分规则创建成功",
    )


@router.put(
    "/admin/points-rules/{rule_id}",
    response_model=ResponseModel[PointsRuleRead],
    summary="管理端更新积分业务规则",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.POINTS_RULES_UPDATE))],
)
async def admin_update_points_rule(
    rule_id: UUID,
    payload: PointsRuleUpdateIn,
    service: AdminMemberEngagement,
) -> ResponseModel[PointsRuleRead]:
    return success_response(
        data=await service.update_points_rule(rule_id, payload),
        request_id=current_request_id(),
        message="积分规则已更新",
    )


@router.post(
    "/admin/direct/points/manual-adjust",
    response_model=ResponseModel[ManualPointsAdjustOut],
    summary="管理端客服人工增发或扣减会员积分（防负余额并记不可变流水）",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.POINTS_ADJUST))],
)
async def admin_manual_adjust_points(
    payload: ManualPointsAdjustIn,
    service: AdminMemberEngagement,
) -> ResponseModel[ManualPointsAdjustOut]:
    return success_response(
        data=await service.manual_adjust_points(payload),
        request_id=current_request_id(),
        message="会员积分调整完成",
    )


__all__ = ["router"]
