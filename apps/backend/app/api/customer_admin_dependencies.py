from typing import Annotated

from fastapi import Depends, Request

from app.api.dependencies import CurrentAdmin, DatabaseSession, get_current_admin, get_resources
from app.core.request_metadata import request_metadata
from app.domains.addresses import AddressService
from app.domains.addresses.repository import AddressRepository
from app.domains.admin.presenters import effective_permissions
from app.services.admin_audit import AdminAuditCoordinator
from app.services.customer_admin import CustomerAdminService
from app.services.security_events import AuditCoordinator


def get_customer_admin(
    request: Request, session: DatabaseSession, current: Annotated[CurrentAdmin, Depends(get_current_admin)]
) -> CustomerAdminService:
    audit = AdminAuditCoordinator(
        audit=AuditCoordinator(
            session=session,
            session_factory=get_resources(request).session_factory,
            actor_id=current.admin.id,
            metadata=request_metadata(request),
        ),
        session=session,
        actor_id=current.admin.id,
        session_id=current.login_session.id,
    )
    return CustomerAdminService(
        session, AddressService(AddressRepository(session)), audit, frozenset(effective_permissions(current.admin))
    )


CustomerAdmin = Annotated[CustomerAdminService, Depends(get_customer_admin)]
