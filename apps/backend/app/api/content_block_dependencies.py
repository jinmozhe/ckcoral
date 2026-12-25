"""内容碎片模块 FastAPI 依赖注入定义。"""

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
from app.services.content_block import ContentBlockService
from app.services.security_events import AuditCoordinator


def get_public_content_block(session: DatabaseSession) -> ContentBlockService:
    return ContentBlockService(session)


def get_admin_content_block(
    request: Request,
    session: DatabaseSession,
    current: Annotated[CurrentAdmin, Depends(get_current_admin)],
) -> ContentBlockService:
    return ContentBlockService(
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


PublicContentBlock = Annotated[ContentBlockService, Depends(get_public_content_block)]
AdminContentBlock = Annotated[ContentBlockService, Depends(get_admin_content_block)]

__all__ = [
    "AdminContentBlock",
    "PublicContentBlock",
    "get_admin_content_block",
    "get_public_content_block",
]
