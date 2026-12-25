"""独立单页模块 FastAPI 依赖注入定义。"""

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
from app.services.content_page import ContentPageService
from app.services.security_events import AuditCoordinator


def get_public_content_page(session: DatabaseSession) -> ContentPageService:
    return ContentPageService(session)


def get_admin_content_page(
    request: Request,
    session: DatabaseSession,
    current: Annotated[CurrentAdmin, Depends(get_current_admin)],
) -> ContentPageService:
    return ContentPageService(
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


PublicContentPage = Annotated[ContentPageService, Depends(get_public_content_page)]
AdminContentPage = Annotated[ContentPageService, Depends(get_admin_content_page)]

__all__ = [
    "AdminContentPage",
    "PublicContentPage",
    "get_admin_content_page",
    "get_public_content_page",
]
