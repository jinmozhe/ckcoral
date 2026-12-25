"""平台客服查询与地址维护的白名单契约。"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.addresses import AddressInput, AddressRead
from app.domains.admin.schemas import AdminUserRead
from app.domains.distribution.schemas import MemberProfileRead
from app.domains.membership.schemas import PointsAccountRead
from app.services.commerce_reporting import AdminWalletRead


class CustomerOrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str
    product_type: str
    total_amount: Decimal
    created_at: datetime


class CustomerOverviewRead(BaseModel):
    user: AdminUserRead
    allowed_sections: list[str]
    member: MemberProfileRead | None
    level_name: str | None
    points: PointsAccountRead | None
    wallets: list[AdminWalletRead] | None
    recent_orders: list[CustomerOrderSummary] | None


class AdminAddressCreate(AddressInput):
    user_id: UUID = Field(description="收货地址所属商城用户")


class AdminAddressRead(AddressRead):
    user_id: UUID
    username: str
    display_name: str | None
    user_phone_e164: str | None
    created_at: datetime
    updated_at: datetime
