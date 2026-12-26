"""平台地址用例及只读跨领域查询；不修改历史订单地址快照。"""

from collections.abc import Awaitable, Callable
from typing import TypeVar
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.batch import BatchCompleted, VersionedBatch
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.pagination import PageResult
from app.db.models.address import UserAddress
from app.db.models.distribution import MemberLevel, MemberProfile, PointsAccount, WalletAccount
from app.db.models.identity import User
from app.db.models.order import Order
from app.db.repositories.commerce_access import CommerceAccessRepository
from app.domains.addresses import AddressInput, AddressRead, AddressService, AddressUpdate
from app.domains.admin.permissions import PermissionCode
from app.domains.admin.schemas import AdminUserRead
from app.domains.distribution.schemas import MemberProfileRead
from app.domains.membership.schemas import PointsAccountRead
from app.services.admin_audit import AdminAuditCoordinator
from app.services.commerce_reporting import AdminWalletRead
from app.services.customer_admin_schemas import (
    AdminAddressCreate,
    AdminAddressRead,
    CustomerOrderSummary,
    CustomerOverviewRead,
)

T = TypeVar("T")


class CustomerAdminService:
    def __init__(
        self,
        session: AsyncSession,
        addresses: AddressService,
        audit: AdminAuditCoordinator,
        permissions: frozenset[str],
    ) -> None:
        self.session, self.addresses, self.audit = session, addresses, audit
        self.access = CommerceAccessRepository(session)
        self.permissions = permissions

    async def overview(self, user_id: UUID) -> CustomerOverviewRead:
        user = await self.session.get(User, user_id)
        if user is None:
            raise AppException(status_code=404, code=ErrorCode.USER_NOT_FOUND, message="用户不存在")
        sections = [name for name in ("members", "points", "wallets", "orders") if f"{name}:read" in self.permissions]
        member = (
            await self.session.scalar(select(MemberProfile).where(MemberProfile.user_id == user_id))
            if "members" in sections
            else None
        )
        level = await self.session.get(MemberLevel, member.level_id) if member and member.level_id else None
        points = (
            await self.session.scalar(select(PointsAccount).where(PointsAccount.user_id == user_id))
            if "points" in sections
            else None
        )
        user_read = AdminUserRead(
            id=user.id,
            username=user.username,
            phone_e164=user.phone_e164,
            member_level_name=level.name if level else None,
            available_points=points.available_points if points else None,
            display_name=user.display_name,
            email=user.email,
            avatar=user.avatar,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
            deleted_at=user.deleted_at,
            deleted_by_id=user.deleted_by_id,
            deleted_by_type=user.deleted_by_type,
            deletion_reason=user.deletion_reason,
            can_restore=user.deleted_at is not None,
        )
        wallets = (
            list(await self.session.scalars(select(WalletAccount).where(WalletAccount.user_id == user_id)))
            if "wallets" in sections
            else None
        )
        orders = (
            list(
                await self.session.scalars(
                    select(Order).where(Order.user_id == user_id).order_by(Order.id.desc()).limit(10)
                )
            )
            if "orders" in sections
            else None
        )
        return CustomerOverviewRead(
            user=user_read,
            allowed_sections=sections,
            member=MemberProfileRead.model_validate(member) if member else None,
            level_name=level.name if level else None,
            points=PointsAccountRead.model_validate(points) if points else None,
            wallets=[AdminWalletRead.model_validate(row) for row in wallets] if wallets is not None else None,
            recent_orders=[CustomerOrderSummary.model_validate(row) for row in orders] if orders is not None else None,
        )

    async def page(
        self,
        page: int,
        page_size: int,
        user_id: UUID | None,
        search: str | None,
        *,
        province_code: str | None = None,
        city_code: str | None = None,
        district_code: str | None = None,
    ) -> PageResult[AdminAddressRead]:
        conditions = []
        if user_id is not None:
            conditions.append(UserAddress.user_id == user_id)
        if province_code:
            conditions.append(UserAddress.province_code == province_code)
        if city_code:
            conditions.append(UserAddress.city_code == city_code)
        if district_code:
            conditions.append(UserAddress.district_code == district_code)
        if search:
            pattern = f"%{search.strip()}%"
            conditions.append(
                or_(
                    User.username.ilike(pattern),
                    User.display_name.ilike(pattern),
                    User.phone_e164.ilike(pattern),
                    UserAddress.receiver_name.ilike(pattern),
                    UserAddress.mobile.ilike(pattern),
                )
            )
        joined = select(UserAddress, User).join(User, User.id == UserAddress.user_id).where(*conditions)
        total = int(await self.session.scalar(select(func.count()).select_from(joined.subquery())) or 0)
        rows = (
            await self.session.execute(
                joined.order_by(UserAddress.id.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        ).all()
        return PageResult.create(
            items=[
                AdminAddressRead(
                    **AddressRead.model_validate(address).model_dump(),
                    user_id=user.id,
                    username=user.username,
                    display_name=user.display_name,
                    user_phone_e164=user.phone_e164,
                    created_at=address.created_at,
                    updated_at=address.updated_at,
                )
                for address, user in rows
            ],
            page=page,
            page_size=page_size,
            total=total,
        )

    async def _owner(self, user_id: UUID) -> None:
        user = await self.access.get_user_for_update(user_id)
        if user is None or user.deleted_at is not None:
            raise AppException(status_code=404, code=ErrorCode.USER_NOT_FOUND, message="用户不存在或已进入回收站")

    async def _write(
        self,
        permission: PermissionCode,
        target_id: UUID | None,
        operation: Callable[[], Awaitable[T]],
        fields: dict[str, object],
    ) -> T:
        return await self.audit.execute(
            action=permission.value,
            permission=permission,
            target_type="user_address",
            target_id=target_id,
            changed_fields=fields,
            operation=operation,
        )

    async def create(self, data: AdminAddressCreate) -> AddressRead:
        async def operation() -> AddressRead:
            await self._owner(data.user_id)
            return await self.addresses.create(data.user_id, AddressInput(**data.model_dump(exclude={"user_id"})))

        return await self._write(PermissionCode.USER_ADDRESSES_CREATE, None, operation, {"user_id": str(data.user_id)})

    async def update(self, address_id: UUID, data: AddressUpdate) -> AddressRead:
        async def operation() -> AddressRead:
            owner = await self.addresses.owner_id(address_id)
            await self._owner(owner)
            return await self.addresses.update(owner, address_id, data)

        return await self._write(
            PermissionCode.USER_ADDRESSES_UPDATE, address_id, operation, {"revision": data.revision}
        )

    async def delete(self, data: VersionedBatch) -> BatchCompleted:
        async def operation() -> BatchCompleted:
            owners = {await self.addresses.owner_id(target.id) for target in data.targets}
            for owner in sorted(owners):
                await self._owner(owner)
            count = await self.addresses.delete_batch([(target.id, target.revision) for target in data.targets])
            return BatchCompleted(completed_count=count)

        return await self._write(
            PermissionCode.USER_ADDRESSES_DELETE,
            None,
            operation,
            {"targets": [{"id": str(target.id), "revision": target.revision} for target in data.targets]},
        )
