"""Advertising identity and audited administration dependencies."""

from typing import Annotated

from fastapi import Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencies import (
    CurrentAdmin,
    DatabaseSession,
    get_current_admin,
    get_current_user,
    get_resources,
)
from app.core.cookies import WEB_COOKIES
from app.core.request_metadata import request_metadata
from app.services.admin_audit import AdminAuditCoordinator
from app.services.advertising import AdvertisingService
from app.services.security_events import AuditCoordinator


def get_public_advertising(session: DatabaseSession) -> AdvertisingService:
    return AdvertisingService(session)


def get_admin_advertising(
    request: Request,
    session: DatabaseSession,
    current: Annotated[CurrentAdmin, Depends(get_current_admin)],
) -> AdvertisingService:
    return AdvertisingService(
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


async def optional_consumer_is_member(
    request: Request,
    response: Response,
    session: DatabaseSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False, scheme_name="ConsumerBearer"))
    ],
) -> bool:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie, Authorization"
    if not request.headers.get("authorization") and not any(
        name in request.cookies for name in (WEB_COOKIES.access, WEB_COOKIES.refresh, WEB_COOKIES.csrf)
    ):
        return False
    # Invalid credentials and dependency outages stay errors; never misclassify them as guests.
    current = await get_current_user(request, session, credentials, None)
    return current.user.phone_verified_at is not None


PublicAdvertising = Annotated[AdvertisingService, Depends(get_public_advertising)]
AdminAdvertising = Annotated[AdvertisingService, Depends(get_admin_advertising)]
OptionalConsumerIsMember = Annotated[bool, Depends(optional_consumer_is_member)]
