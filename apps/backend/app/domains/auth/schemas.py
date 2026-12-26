import re
import uuid
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.password_policy import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]{3,50}$")
_REGISTER_USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{3,30}$")
_PHONE_E164_PATTERN = r"^(?:\+852[0-9]{8}|\+861[3-9][0-9]{9})$"
_CONSUMER_PASSWORD_MAX_LENGTH = 16
SmsPurpose = Literal["login", "register", "reset_password"]


def normalize_username(value: str) -> str:
    normalized = value.strip().lower()
    if not _USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError("username must be 3-50 lowercase letters, digits, dot, underscore, or hyphen")
    return normalized


class UserPrincipalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    username: str
    display_name: str | None
    email: str | None
    avatar: str | None = Field(default=None, description="用户头像站内资源路径")
    is_active: bool
    created_at: datetime
    updated_at: datetime


class RefreshSessionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID
    access_expires_at: datetime
    idle_expires_at: datetime
    absolute_expires_at: datetime


class WechatLoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=256, repr=False, description="微信一次性登录 code，不接受客户端 OpenID")


class ConsumerRefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str = Field(min_length=64, max_length=64, repr=False)


class ConsumerUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    display_name: str | None
    avatar: str | None
    phone_bound: bool
    phone_masked: str | None


class ConsumerPhoneBindIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=256, repr=False, description="用户主动授权得到的一次性手机号 code")


class ConsumerSessionRead(BaseModel):
    user: ConsumerUserRead
    session_id: UUID
    access_token: str = Field(repr=False)
    refresh_token: str = Field(repr=False)
    access_expires_at: datetime
    idle_expires_at: datetime
    absolute_expires_at: datetime


class ConsumerCapabilitiesRead(BaseModel):
    login_enabled: bool


class SmsSendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(
        pattern=_PHONE_E164_PATTERN,
        repr=False,
        description="支持香港 8 位手机号（+852）或中国大陆手机号（+86）",
    )
    purpose: SmsPurpose = Field(default="login", description="短信验证码业务用途：login/register/reset_password")


class SmsLoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(
        pattern=_PHONE_E164_PATTERN,
        repr=False,
        description="支持香港 8 位手机号（+852）或中国大陆手机号（+86）",
    )
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$", repr=False)


class WebPasswordLoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(min_length=3, max_length=64, description="用户名、8 位香港手机号或完整 E.164 手机号")
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH, repr=False, description="登录密码")

    @field_validator("identifier")
    @classmethod
    def strip_identifier(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("登录账号不能为空")
        return cleaned


class WebRegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(
        pattern=_PHONE_E164_PATTERN,
        repr=False,
        description="已接收短信验证码的手机号（支持 +852 与 +86）",
    )
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$", repr=False)
    username: str = Field(min_length=3, max_length=30, description="会员用户名（3 至 30 位字母、数字或下划线）")
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=_CONSUMER_PASSWORD_MAX_LENGTH,
        repr=False,
        description="登录密码（6 至 16 位）",
    )
    agreed_terms: bool = Field(strict=True, description="是否已阅读并同意注册服务协议")
    agreed_terms_version: int | None = Field(
        default=None, gt=0, description="客户端展示的注册协议版本号，用于一致性校验"
    )

    @field_validator("username")
    @classmethod
    def validate_register_username(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _REGISTER_USERNAME_PATTERN.fullmatch(normalized):
            raise ValueError("用户名须为 3 至 30 位英文字母、数字或下划线")
        return normalized


class WebPasswordResetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(
        pattern=_PHONE_E164_PATTERN,
        repr=False,
        description="已登记手机号（支持 +852 与 +86）",
    )
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$", repr=False)
    new_password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=_CONSUMER_PASSWORD_MAX_LENGTH,
        repr=False,
        description="新登录密码（6 至 16 位）",
    )


class SmsChallengeRead(BaseModel):
    challenge_id: UUID
    expires_in: int = 300
    retry_after: int = 60


class WebCapabilitiesRead(BaseModel):
    login_enabled: bool
    registration_enabled: bool
    password_login_enabled: bool = True
    guest_browse_enabled: bool = True


class WebSessionRead(RefreshSessionOut):
    user: ConsumerUserRead
