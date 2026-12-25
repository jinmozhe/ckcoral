import json
from unittest.mock import AsyncMock

import httpx
import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.config import Settings
from app.core.exceptions import AppException
from app.services.tencent_sms import SmsChallenges


def sms_settings():
    return Settings(
        _env_file=None,
        WEB_LOGIN_ENABLED=True,
        WEB_JWT_SECRET="unit-web-jwt-00000000000000000000000",
        WEB_TOKEN_HMAC_KEY="unit-web-hmac-0000000000000000000000",
        TENCENT_SMS_SECRET_ID="unit-secret-id",
        TENCENT_SMS_SECRET_KEY="unit-secret-key",
        TENCENT_SMS_APP_ID="unit-app",
        TENCENT_SMS_SIGN_NAME="unit-sign",
        TENCENT_SMS_TEMPLATE_ID="unit-template",
    )


@pytest.mark.asyncio
async def test_failed_provider_response_never_creates_valid_challenge():
    redis = AsyncMock(spec=Redis)
    redis.eval.return_value = [1, 60]
    requests = []

    def provider(request):
        requests.append(request)
        return httpx.Response(200, json={"Response": {"Error": {"Code": "FailedOperation"}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as http:
        with pytest.raises(AppException) as error:
            await SmsChallenges(sms_settings(), redis, "192.0.2.1", http).send("+8613800000000")
    assert error.value.status_code == 503
    assert len(requests) == 1
    redis.set.assert_not_awaited()


@pytest.mark.asyncio
async def test_rate_limit_dependency_failure_prevents_sms_side_effect():
    redis = AsyncMock(spec=Redis)
    redis.eval.side_effect = RedisConnectionError("unavailable")

    def provider(request):
        pytest.fail("SMS must not be sent when rate limiting is unavailable")

    async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as http:
        with pytest.raises(AppException) as error:
            await SmsChallenges(sms_settings(), redis, "192.0.2.1", http).send("+8613800000000")
    assert error.value.status_code == 503
    redis.set.assert_not_awaited()


@pytest.mark.asyncio
async def test_success_stores_only_digest_and_sets_expiration():
    redis = AsyncMock(spec=Redis)
    redis.eval.return_value = [1, 60]
    sent = {}

    def provider(request):
        sent.update(json.loads(request.content))
        assert request.headers["X-TC-Action"] == "SendSms"
        assert request.headers["Authorization"].startswith("TC3-HMAC-SHA256 ")
        return httpx.Response(200, json={"Response": {"SendStatusSet": [{"Code": "Ok"}]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as http:
        challenge = await SmsChallenges(sms_settings(), redis, "192.0.2.1", http).send("+8613800000000")
    assert sent["PhoneNumberSet"] == ["+8613800000000"]
    code, minutes = sent["TemplateParamSet"]
    assert len(code) == 6 and code.isdigit() and minutes == "5"
    args, kwargs = redis.set.await_args
    assert str(challenge) in args[0] and "+8613800000000" not in args[0]
    assert len(args[1]) == 64 and args[1] != code
    assert kwargs["ex"] == 300
