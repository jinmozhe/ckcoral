from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response

from app.api.dependencies import (
    DatabaseSession,
    UserPrincipal,
    get_request_settings,
    get_resources,
    require_consumer_response,
    require_web_csrf_pair,
    require_web_origin,
)
from app.core.context import current_request_id
from app.core.cookies import WEB_COOKIES, clear_auth_cookies, set_auth_cookies
from app.core.request_metadata import request_metadata
from app.core.response import ResponseModel, success_response
from app.domains.auth.schemas import (
    ConsumerUserRead,
    RefreshSessionOut,
    SmsChallengeRead,
    SmsLoginIn,
    SmsSendIn,
    WebCapabilitiesRead,
    WebSessionRead,
)
from app.services.authentication import SessionArtifacts
from app.services.web_auth import WebAuthService, web_auth_error

router = APIRouter(prefix="/auth/web", tags=["消费者网页认证"], dependencies=[Depends(require_consumer_response)])


def service(request: Request, session: DatabaseSession) -> WebAuthService:
    resources = get_resources(request)
    return WebAuthService(
        session=session,
        session_factory=resources.session_factory,
        settings=get_request_settings(request),
        redis=resources.redis,
        metadata=request_metadata(request),
        sms_http=resources.sms_http,
    )


WebAuth = Annotated[WebAuthService, Depends(service)]


def _cookies(response: Response, request: Request, artifacts: SessionArtifacts) -> None:
    settings = get_request_settings(request)
    set_auth_cookies(
        response,
        names=WEB_COOKIES,
        access_token=artifacts.access_token,
        refresh_token=artifacts.refresh_token,
        csrf_token=artifacts.csrf_token,
        access_max_age=settings.web_access_ttl_seconds,
        refresh_max_age=max(0, int((artifacts.idle_expires_at - datetime.now(UTC)).total_seconds())),
        settings=settings,
    )


def _session(artifacts: SessionArtifacts) -> RefreshSessionOut:
    return RefreshSessionOut(
        session_id=artifacts.session_id,
        access_expires_at=artifacts.access_expires_at,
        idle_expires_at=artifacts.idle_expires_at,
        absolute_expires_at=artifacts.absolute_expires_at,
    )


@router.get("/capabilities", response_model=ResponseModel[WebCapabilitiesRead], summary="查询网页短信登录开放状态")
async def capabilities(request: Request) -> ResponseModel[WebCapabilitiesRead]:
    settings = get_request_settings(request)
    return success_response(
        data=WebCapabilitiesRead(
            login_enabled=settings.web_login_enabled,
            registration_enabled=settings.web_login_enabled and settings.web_registration_enabled,
        ),
        request_id=current_request_id(),
    )


@router.post(
    "/sms",
    response_model=ResponseModel[SmsChallengeRead],
    dependencies=[Depends(require_web_origin)],
    summary="发送网页登录短信验证码",
)
async def send_sms(payload: SmsSendIn, auth: WebAuth) -> ResponseModel[SmsChallengeRead]:
    challenge = await auth.send_sms(payload.phone)
    return success_response(data=SmsChallengeRead(challenge_id=challenge), request_id=current_request_id())


@router.post(
    "/login",
    response_model=ResponseModel[WebSessionRead],
    dependencies=[Depends(require_web_origin)],
    summary="手机号验证码登录消费者网页",
)
async def login(
    payload: SmsLoginIn, request: Request, response: Response, auth: WebAuth
) -> ResponseModel[WebSessionRead]:
    user, artifacts = await auth.login(payload.phone, payload.challenge_id, payload.code)
    _cookies(response, request, artifacts)
    return success_response(
        data=WebSessionRead(**_session(artifacts).model_dump(), user=ConsumerUserRead.model_validate(user)),
        request_id=current_request_id(),
    )


@router.post("/refresh", response_model=ResponseModel[RefreshSessionOut], summary="轮换消费者网页会话")
async def refresh(
    request: Request,
    response: Response,
    auth: WebAuth,
    csrf: Annotated[str, Depends(require_web_csrf_pair)],
    raw: Annotated[str | None, Cookie(alias=WEB_COOKIES.refresh)] = None,
) -> ResponseModel[RefreshSessionOut]:
    if raw is None or len(raw) != 64:
        raise web_auth_error()
    artifacts = await auth.refresh(raw, csrf)
    _cookies(response, request, artifacts)
    return success_response(data=_session(artifacts), request_id=current_request_id())


@router.post("/logout", response_model=ResponseModel[None], summary="退出消费者网页会话")
async def logout(request: Request, response: Response, auth: WebAuth, current: UserPrincipal) -> ResponseModel[None]:
    await auth.logout(current.user.id, current.login_session.id)
    clear_auth_cookies(response, names=WEB_COOKIES, settings=get_request_settings(request))
    return success_response(data=None, request_id=current_request_id())
