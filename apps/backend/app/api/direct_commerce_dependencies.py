"""CK Coral 单件直购与批次管理 FastAPI 依赖注入定义。"""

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
from app.services.direct_commerce import DirectCommerceService
from app.services.security_events import AuditCoordinator


def get_public_direct_commerce(session: DatabaseSession) -> DirectCommerceService:
    return DirectCommerceService(session)


def get_admin_direct_commerce(
    request: Request,
    session: DatabaseSession,
    current: Annotated[CurrentAdmin, Depends(get_current_admin)],
) -> DirectCommerceService:
    return DirectCommerceService(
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


PublicDirectCommerce = Annotated[DirectCommerceService, Depends(get_public_direct_commerce)]
AdminDirectCommerce = Annotated[DirectCommerceService, Depends(get_admin_direct_commerce)]

__all__ = ["AdminDirectCommerce", "PublicDirectCommerce"]
