import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import Settings
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.domains.admin.schemas import AdminUserCreateIn, AdminUserUpdateIn
from app.services.admin_management import AdminManagementService


def _service() -> AdminManagementService:
    password_manager = SimpleNamespace(hash=AsyncMock(return_value="hashed-initial-password"))
    service = AdminManagementService(
        session=AsyncMock(),
        session_factory=AsyncMock(),
        settings=Settings.model_construct(environment="test", redis_mode="disabled"),
        password_manager=password_manager,
        metadata=AsyncMock(),
        actor_id=uuid.uuid7(),
    )
    service.users.lock_phone = AsyncMock()
    service.users.get_by_username = AsyncMock(return_value=None)
    service.users.get_by_phone = AsyncMock(return_value=None)
    service.users.add = MagicMock()
    service.customer_accounts = SimpleNamespace(initialize_in_open_transaction=AsyncMock())

    async def execute(**kwargs):
        user = await kwargs["operation"]()
        now = datetime.now(UTC)
        user.created_at = now
        user.updated_at = now
        return user

    service.audit.execute = AsyncMock(side_effect=execute)
    return service


def test_admin_user_create_input_normalizes_phone_and_profile_fields() -> None:
    payload = AdminUserCreateIn(
        phone_e164="  91234567  ",
        username="  New-User  ",
        initial_password="initial-password",
        display_name="   ",
    )

    assert payload.phone_e164 == "+85291234567"
    assert payload.username == "new-user"
    assert payload.display_name is None
    assert payload.is_active is True


def test_admin_user_update_input_normalizes_required_phone_and_username() -> None:
    payload = AdminUserUpdateIn(
        phone_e164="13800138000",
        username="  Updated_User ",
        display_name="  ",
    )

    assert payload.phone_e164 == "+8613800138000"
    assert payload.username == "updated_user"
    assert payload.display_name is None


@pytest.mark.asyncio
async def test_admin_create_user_hashes_password_without_creating_session() -> None:
    service = _service()
    payload = AdminUserCreateIn(
        phone_e164="+85291234567",
        username="managed-user",
        initial_password="initial-password",
        display_name="Managed User",
        is_active=False,
    )

    result = await service.create_user(payload)

    service.password_manager.hash.assert_awaited_once_with("initial-password")
    service.users.lock_phone.assert_awaited_once_with("+85291234567")
    service.users.add.assert_called_once()
    created_user = service.users.add.call_args.args[0]
    service.customer_accounts.initialize_in_open_transaction.assert_awaited_once_with(created_user.id)
    assert created_user.phone_e164 == "+85291234567"
    assert created_user.phone_verification_source == "admin_managed"
    assert created_user.phone_verified_at is not None
    assert created_user.email is None
    assert created_user.password_hash == "hashed-initial-password"
    assert created_user.is_active is False
    service.audit.execute.assert_awaited_once()
    audit_input = service.audit.execute.await_args.kwargs
    assert audit_input["action"] == "users:create"
    assert audit_input["changed_fields"] == {
        "created": True,
        "is_active": False,
        "has_phone": True,
        "has_display_name": True,
    }
    assert "password" not in str(audit_input["changed_fields"])
    assert "91234567" not in str(audit_input["changed_fields"])
    assert result.username == "managed-user"
    assert result.phone_e164 == "+85291234567"


@pytest.mark.asyncio
async def test_admin_create_user_rejects_soft_deleted_identifier_conflict() -> None:
    service = _service()
    service.users.get_by_username.return_value = SimpleNamespace(deleted_at=datetime.now(UTC))

    with pytest.raises(AppException) as error:
        await service.create_user(
            AdminUserCreateIn(phone_e164="+85291234567", username="managed-user", initial_password="initial-password")
        )

    assert error.value.status_code == 409
    assert error.value.code == ErrorCode.STATE_CONFLICT
    service.users.add.assert_not_called()


@pytest.mark.asyncio
async def test_admin_create_user_rejects_duplicate_phone() -> None:
    service = _service()
    service.users.get_by_phone.return_value = SimpleNamespace(id=uuid.uuid7())

    with pytest.raises(AppException) as error:
        await service.create_user(
            AdminUserCreateIn(phone_e164="+85291234567", username="managed-user", initial_password="initial-password")
        )

    assert error.value.status_code == 409
    assert error.value.code == ErrorCode.STATE_CONFLICT
    service.users.add.assert_not_called()


@pytest.mark.asyncio
async def test_admin_create_user_propagates_account_initialization_failure() -> None:
    service = _service()
    service.customer_accounts.initialize_in_open_transaction.side_effect = RuntimeError("initialization failed")
    with pytest.raises(RuntimeError, match="initialization failed"):
        await service.create_user(
            AdminUserCreateIn(phone_e164="+85291234567", username="managed-user", initial_password="initial-password")
        )


@pytest.mark.asyncio
async def test_admin_create_user_requires_authentication(client) -> None:
    response = await client.post(
        "/api/v1/admin/users",
        headers={"Origin": "http://localhost:3001"},
        json={"phone_e164": "+85291234567", "username": "managed-user", "initial_password": "initial-password"},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_browser_registration_capability_is_retired(client) -> None:
    response = await client.get("/api/v1/system/capabilities")
    assert response.status_code == 404
