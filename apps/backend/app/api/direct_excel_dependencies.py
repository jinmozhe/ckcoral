"""CK Coral 阶段 4 Excel 批量导入导出、新单提醒与销量看板 FastAPI 依赖注入。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.api.dependencies import CurrentAdmin, DatabaseSession, get_current_admin, get_resources
from app.core.request_metadata import request_metadata
from app.services.admin_audit import AdminAuditCoordinator
from app.services.direct_excel_ops import DirectExcelOpsService
from app.services.security_events import AuditCoordinator


def get_admin_direct_excel_ops(
    request: Request,
    session: DatabaseSession,
    current: Annotated[CurrentAdmin, Depends(get_current_admin)],
) -> DirectExcelOpsService:
    return DirectExcelOpsService(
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


AdminDirectExcelOps = Annotated[DirectExcelOpsService, Depends(get_admin_direct_excel_ops)]

__all__ = ["AdminDirectExcelOps"]
