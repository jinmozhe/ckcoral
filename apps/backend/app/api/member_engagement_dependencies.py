"""CK Coral 阶段 3 会员互动、积分规则与公开反馈板 FastAPI 依赖定义。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.api.dependencies import (
    CurrentAdmin,
    DatabaseSession,
    get_current_admin,
    get_resources,
)
from app.core.request_metadata import request_metadata
from app.services.admin_audit import AdminAuditCoordinator
from app.services.member_engagement import MemberEngagementService
from app.services.security_events import AuditCoordinator


def get_public_member_engagement(session: DatabaseSession) -> MemberEngagementService:
    return MemberEngagementService(session)


def get_admin_member_engagement(
    request: Request,
    session: DatabaseSession,
    current: Annotated[CurrentAdmin, Depends(get_current_admin)],
) -> MemberEngagementService:
    return MemberEngagementService(
        session,
        actor_id=current.admin.id,
        audit=AdminAuditCoordinator(
            audit=AuditCoordinator(
                session=session,
                session_factory=get_resources(request).session_factory,
                actor_id=current.admin.id,
                metadata=request_metadata(request),
            ),
            session=session,
            actor_id=current.admin.id,
            session_id=current.login_session.id,
        ),
    )


PublicMemberEngagement = Annotated[MemberEngagementService, Depends(get_public_member_engagement)]
AdminMemberEngagement = Annotated[MemberEngagementService, Depends(get_admin_member_engagement)]

__all__ = ["AdminMemberEngagement", "PublicMemberEngagement"]
