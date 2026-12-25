"""Tencent Cloud SendSms v2021-01-11, TC3 signature and one-time challenges."""

import asyncio
import hashlib
import hmac
import json
import secrets
import time
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.cache_keys import cache_keys
from app.core.config import Settings
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.rate_limit import enforce_rate_limit
from app.core.security import token_digest

SmsPurpose = Literal["login", "register", "reset_password"]

_SMS_CALL_FAILURES = (httpx.HTTPError, TimeoutError, ValueError)

_VERIFY = """
local expected = redis.call('GET', KEYS[1])
if not expected then return 0 end
local attempts = redis.call('INCR', KEYS[2])
if attempts == 1 then redis.call('EXPIRE', KEYS[2], 300) end
if attempts > 5 then redis.call('DEL', KEYS[1]); return 0 end
if expected == ARGV[1] then redis.call('DEL', KEYS[1], KEYS[2]); return 1 end
if attempts == 5 then redis.call('DEL', KEYS[1]) end
return 0
"""


def _unavailable(message: str = "短信服务暂时不可用，请稍后重试") -> AppException:
    return AppException(status_code=503, code=ErrorCode.SERVICE_UNAVAILABLE, message=message)


def _signed_headers(settings: Settings, body: bytes, timestamp: int) -> dict[str, str]:
    date = datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d")
    scope = f"{date}/sms/tc3_request"
    canonical = (
        "POST\n/\n\ncontent-type:application/json; charset=utf-8\nhost:sms.tencentcloudapi.com\n\n"
        f"content-type;host\n{hashlib.sha256(body).hexdigest()}"
    )
    signing = f"TC3-HMAC-SHA256\n{timestamp}\n{scope}\n{hashlib.sha256(canonical.encode()).hexdigest()}"
    key = ("TC3" + settings.tencent_sms_secret_key).encode()
    for value in (date, "sms", "tc3_request"):
        key = hmac.new(key, value.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, signing.encode(), hashlib.sha256).hexdigest()
    return {
        "Authorization": f"TC3-HMAC-SHA256 Credential={settings.tencent_sms_secret_id}/{scope}, SignedHeaders=content-type;host, Signature={signature}",
        "Content-Type": "application/json; charset=utf-8",
        "X-TC-Action": "SendSms",
        "X-TC-Version": "2021-01-11",
        "X-TC-Timestamp": str(timestamp),
        "X-TC-Region": settings.tencent_sms_region,
    }


class SmsChallenges:
    def __init__(
        self, settings: Settings, redis: Redis | None, ip: str | None, http: httpx.AsyncClient | None = None
    ) -> None:
        self.settings, self.redis, self.ip = settings, redis, ip
        self.http = http
        self.keys = cache_keys(settings)

    def _key(self, phone: str, challenge_id: UUID, purpose: SmsPurpose) -> str:
        _, key = self.settings.validate_web_login()
        return self.keys.web_session(f"sms:{purpose}:{token_digest(phone, key)}:{challenge_id}")

    async def send(self, phone: str, *, purpose: SmsPurpose = "login") -> UUID:
        if not self.settings.web_login_enabled or self.redis is None or self.http is None:
            raise _unavailable("网页短信服务尚未开放")
        _, key = self.settings.validate_web_login()
        identity = token_digest(phone, key)
        for suffix, limit, seconds in (("minute", 1, 60), ("hour", 5, 3600), ("day", 10, 86400)):
            await enforce_rate_limit(
                self.redis,
                key=self.keys.login_identifier(f"sms:{suffix}:{identity}"),
                limit=limit,
                window_seconds=seconds,
            )
        await enforce_rate_limit(
            self.redis,
            key=self.keys.login_ip(f"sms:{token_digest(self.ip or 'unknown', key)}"),
            limit=20,
            window_seconds=3600,
        )
        code = f"{secrets.randbelow(1000000):06d}"
        payload = {
            "PhoneNumberSet": [phone],
            "SmsSdkAppId": self.settings.tencent_sms_app_id,
            "SignName": self.settings.tencent_sms_sign_name,
            "TemplateId": self.settings.tencent_sms_template_id,
            "TemplateParamSet": [code, "5"],
        }
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        try:
            async with asyncio.timeout(12):
                response = await self.http.post(
                    "https://sms.tencentcloudapi.com/",
                    content=body,
                    headers=_signed_headers(self.settings, body, int(time.time())),
                )
            if response.status_code != 200 or len(response.content) > 16384:
                raise _unavailable()
            result = response.json()
        except _SMS_CALL_FAILURES:
            raise _unavailable("短信发送结果未确认，请稍后重新获取") from None
        envelope = result.get("Response") if isinstance(result, dict) else None
        statuses = envelope.get("SendStatusSet") if isinstance(envelope, dict) else None
        if (
            not isinstance(statuses, list)
            or len(statuses) != 1
            or not isinstance(statuses[0], dict)
            or statuses[0].get("Code") != "Ok"
        ):
            raise _unavailable()
        challenge_id = new_uuid7()
        try:
            await self.redis.set(
                self._key(phone, challenge_id, purpose),
                token_digest(f"{purpose}:{phone}:{code}", key),
                ex=300,
            )
        except RedisError:
            raise _unavailable("验证码保存失败，请稍后重新获取") from None
        return challenge_id

    async def consume(self, phone: str, challenge_id: UUID, code: str, *, purpose: SmsPurpose = "login") -> None:
        if not self.settings.web_login_enabled or self.redis is None:
            raise _unavailable("网页短信服务尚未开放")
        _, secret = self.settings.validate_web_login()
        key = self._key(phone, challenge_id, purpose)
        await enforce_rate_limit(
            self.redis,
            key=self.keys.login_ip(f"sms-verify:{token_digest(self.ip or 'unknown', secret)}"),
            limit=30,
            window_seconds=900,
        )
        try:
            valid = await self.redis.eval(
                _VERIFY, 2, key, f"{key}:attempts", token_digest(f"{purpose}:{phone}:{code}", secret)
            )
        except RedisError:
            raise _unavailable() from None
        if valid != 1:
            raise AppException(
                status_code=401,
                code=ErrorCode.AUTH_INVALID_CREDENTIALS,
                message="验证码无效、已使用或已过期，请重新获取",
            )
