"""CK Coral 阶段 3 路由：会员直购摘要、积分规则配置、人工调分与公开反馈板。"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.api.dependencies import (
    AssetServiceDependency,
    UserPrincipal,
    require_admin_csrf,
    require_permission,
    require_web_csrf_pair,
    require_web_origin,
)
from app.api.member_engagement_dependencies import AdminMemberEngagement, PublicMemberEngagement
from app.core.batch import BatchCompleted
from app.core.context import current_request_id
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.pagination import PageResult
from app.core.response import ResponseModel, success_response
from app.domains.admin.permissions import PermissionCode
from app.domains.assets.schemas import AssetRead, UploaderType, UploadScene
from app.services.assets import AssetUploader
from app.services.member_engagement_schemas import (
    AdminFeedbackRead,
    FeedbackBatchDeleteIn,
    FeedbackBatchVisibilityIn,
    FeedbackCreateIn,
    FeedbackEligibilityRead,
    FeedbackReplyIn,
    ManualPointsAdjustIn,
    ManualPointsAdjustOut,
    MemberDirectSummaryRead,
    MemberPointsLedgerRead,
    PointsRuleCreateIn,
    PointsRuleRead,
    PointsRuleUpdateIn,
    PublicFeedbackRead,
)

router = APIRouter(tags=["积分规则与交易反馈"])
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
    "/feedbacks",
    response_model=ResponseModel[PageResult[PublicFeedbackRead]],
    summary="分页查询公开的会员交易后反馈",
)
async def list_public_feedbacks(
    service: PublicMemberEngagement,
    page: Page = 1,
    page_size: PageSize = 12,
) -> ResponseModel[PageResult[PublicFeedbackRead]]:
    return success_response(
        data=await service.list_public_feedbacks(page=page, page_size=page_size),
        request_id=current_request_id(),
    )


@router.get(
    "/feedbacks/eligibility",
    response_model=ResponseModel[FeedbackEligibilityRead],
    summary="检查当前会员是否具备发表交易反馈的资格（需至少有一笔已完成直购单）",
)
async def get_feedback_eligibility(
    current: UserPrincipal,
    service: PublicMemberEngagement,
) -> ResponseModel[FeedbackEligibilityRead]:
    return success_response(
        data=await service.feedback_eligibility(user_id=current.user.id),
        request_id=current_request_id(),
    )


@router.post(
    "/feedbacks/images",
    response_model=ResponseModel[AssetRead],
    status_code=201,
    dependencies=[Depends(require_web_origin), Depends(require_web_csrf_pair)],
    summary="已成交会员上传交易反馈附图（单张 JPG/PNG/WebP，最大 5MB）",
)
async def upload_feedback_image(
    file: Annotated[UploadFile, File(description="反馈附图文件")],
    current: UserPrincipal,
    service: PublicMemberEngagement,
    assets: AssetServiceDependency,
) -> ResponseModel[AssetRead]:
    eligibility = await service.feedback_eligibility(user_id=current.user.id)
    if not eligibility.can_submit:
        raise AppException(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message=eligibility.reason or "僅限已有已完成交易訂單的會員上傳評價圖片",
        )
    asset = await assets.upload(
        source=file.file,
        original_name=file.filename or "",
        scene=UploadScene.FEEDBACK,
        uploader=AssetUploader(type=UploaderType.USER, id=current.user.id),
    )
    return success_response(data=asset, request_id=current_request_id(), message="反馈附图上传成功")


@router.post(
    "/feedbacks",
    response_model=ResponseModel[PublicFeedbackRead],
    status_code=201,
    dependencies=[Depends(require_web_origin), Depends(require_web_csrf_pair)],
    summary="已成交会员发表交易后公开反馈（最多附 6 张图）",
)
async def create_feedback(
    payload: FeedbackCreateIn,
    current: UserPrincipal,
    service: PublicMemberEngagement,
) -> ResponseModel[PublicFeedbackRead]:
    return success_response(
        data=await service.create_feedback(user_id=current.user.id, payload=payload),
        request_id=current_request_id(),
        message="評價發表成功，感謝您的反饋",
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


@router.get(
    "/admin/feedbacks",
    response_model=ResponseModel[PageResult[AdminFeedbackRead]],
    summary="管理端分页查询全部客户反馈",
    dependencies=[Depends(require_permission(PermissionCode.FEEDBACKS_READ))],
)
async def admin_list_feedbacks(
    service: AdminMemberEngagement,
    page: Page = 1,
    page_size: PageSize = 20,
    is_visible: Annotated[bool | None, Query()] = None,
    has_reply: Annotated[bool | None, Query()] = None,
    keyword: Annotated[str | None, Query(max_length=120)] = None,
) -> ResponseModel[PageResult[AdminFeedbackRead]]:
    return success_response(
        data=await service.admin_list_feedbacks(
            page=page,
            page_size=page_size,
            is_visible=is_visible,
            has_reply=has_reply,
            keyword=keyword,
        ),
        request_id=current_request_id(),
    )


@router.put(
    "/admin/feedbacks/{feedback_id}/reply",
    response_model=ResponseModel[AdminFeedbackRead],
    summary="管理端回复或更新客户反馈官方答复",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.FEEDBACKS_UPDATE))],
)
async def admin_reply_feedback(
    feedback_id: UUID,
    payload: FeedbackReplyIn,
    service: AdminMemberEngagement,
) -> ResponseModel[AdminFeedbackRead]:
    return success_response(
        data=await service.admin_reply_feedback(feedback_id, payload),
        request_id=current_request_id(),
        message="官方回复已保存",
    )


@router.patch(
    "/admin/feedbacks/visibility/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="管理端批量控制客户反馈前台显隐",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.FEEDBACKS_UPDATE))],
)
async def admin_batch_feedback_visibility(
    payload: FeedbackBatchVisibilityIn,
    service: AdminMemberEngagement,
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.admin_batch_visibility(payload),
        request_id=current_request_id(),
    )


@router.post(
    "/admin/feedbacks/delete/batch",
    response_model=ResponseModel[BatchCompleted],
    summary="管理端批量永久删除客户反馈",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.FEEDBACKS_DELETE))],
)
async def admin_batch_delete_feedbacks(
    payload: FeedbackBatchDeleteIn,
    service: AdminMemberEngagement,
) -> ResponseModel[BatchCompleted]:
    return success_response(
        data=await service.admin_batch_delete_feedbacks(payload),
        request_id=current_request_id(),
    )


@router.delete(
    "/admin/feedbacks/{feedback_id}",
    response_model=ResponseModel[bool],
    summary="管理端单条永久删除客户反馈",
    dependencies=[Depends(require_admin_csrf), Depends(require_permission(PermissionCode.FEEDBACKS_DELETE))],
)
async def admin_delete_feedback(
    feedback_id: UUID,
    service: AdminMemberEngagement,
) -> ResponseModel[bool]:
    return success_response(
        data=await service.admin_delete_feedback(feedback_id),
        request_id=current_request_id(),
        message="客户反馈已删除",
    )


__all__ = ["router"]
