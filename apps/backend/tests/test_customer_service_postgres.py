"""客服读取权限及地址批量回滚；复用显式隔离库事务 fixture，不执行迁移。"""

from unittest.mock import Mock

import pytest

from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.db.models import User
from app.db.models.address import UserAddress
from app.db.models.distribution import PointsAccount, WalletAccount
from app.domains.addresses import AddressService
from app.domains.addresses.repository import AddressRepository
from app.services.admin_audit import AdminAuditCoordinator
from app.services.customer_admin import CustomerAdminService
from tests.test_miniapp_account_postgres import factory as factory

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_overview_does_not_expose_finance_without_section_permission(factory):
    owner = new_uuid7()
    async with factory() as session:
        session.add(User(id=owner, username=f"overview-{owner}"))
        await session.flush()
        session.add_all(
            [
                PointsAccount(user_id=owner, available_points=25),
                WalletAccount(user_id=owner, wallet_type="commission"),
            ]
        )
        await session.commit()
        service = CustomerAdminService(
            session,
            AddressService(AddressRepository(session)),
            Mock(spec=AdminAuditCoordinator),
            frozenset({"users:read"}),
        )
        result = await service.overview(owner)
        assert result.user.id == owner
        assert result.allowed_sections == []
        assert result.points is result.wallets is result.member is result.recent_orders is None
        service.permissions = frozenset({"users:read", "points:read"})
        result = await service.overview(owner)
        assert result.allowed_sections == ["points"]
        assert result.points.available_points == 25
        assert result.wallets is None


async def test_address_batch_checks_all_versions_before_default_promotion(factory):
    owner = new_uuid7()
    async with factory() as session:
        session.add(User(id=owner, username=f"address-{owner}"))
        await session.flush()
        addresses = [
            UserAddress(
                id=new_uuid7(),
                user_id=owner,
                receiver_name=f"收件人{index}",
                mobile="13800000000",
                province_code="110000",
                city_code="110100",
                district_code="110101",
                province="北京市",
                city="北京市",
                district="东城区",
                street_address="测试地址",
                is_default=index == 0,
                revision=1,
            )
            for index in range(3)
        ]
        session.add_all(addresses)
        await session.commit()
        service = AddressService(AddressRepository(session))
        with pytest.raises(AppException) as error:
            await service.delete_batch([(addresses[0].id, 1), (addresses[1].id, 2)])
        assert error.value.code == "ADDRESS_REVISION_CONFLICT"
        rows = await service.list_for_user(owner)
        assert len(rows) == 3 and sum(row.is_default for row in rows) == 1
        assert all(row.revision == 1 for row in rows)
        assert await service.delete_batch([(addresses[0].id, 1), (addresses[1].id, 1)]) == 2
        rows = await service.list_for_user(owner)
        assert len(rows) == 1 and rows[0].id == addresses[2].id
        assert rows[0].is_default and rows[0].revision == 2
