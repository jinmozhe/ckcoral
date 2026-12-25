"""Consumer browser sessions authenticated by a verified SMS challenge."""

import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.cache_keys import cache_keys
from app.core.config import Settings
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.rate_limit import acquire_refresh_lock, release_refresh_lock
from app.core.request_metadata import RequestMetadata
from app.core.security import create_access_token, new_opaque_token, token_digest
from app.db.models import User, UserRefreshToken, UserSession
from app.db.repositories import SecurityRepository, SessionRepository, UserRepository
from app.db.transaction import transaction_scope
from app.services.authentication import SessionArtifacts
from app.services.customer_accounts import CustomerAccountsService
from app.services.security_events import SecurityEventWriter, login_event
from app.services.tencent_sms import SmsChallenges


def web_auth_error(code: ErrorCode = ErrorCode.AUTH_TOKEN_INVALID) -> AppException:
    return AppException(
        status_code=401, code=code, message="登录状态已失效，请重新登录", headers={"WWW-Authenticate": "Cookie"}
    )


class WebAuthService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        redis: Redis | None,
        metadata: RequestMetadata,
        sms_http: httpx.AsyncClient | None = None,
    ) -> None:
        self.session, self.settings, self.redis, self.metadata = session, settings, redis, metadata
        self.sessions, self.users = SessionRepository(session), UserRepository(session)
        self.events = SecurityEventWriter(session_factory)
        self.keys = cache_keys(settings)
        self.sms_http = sms_http

    async def send_sms(self, phone: str) -> UUID:
        return await SmsChallenges(self.settings, self.redis, self.metadata.ip_address, self.sms_http).send(phone)

    def secrets(self) -> tuple[str, str]:
        if not self.settings.web_login_enabled:
            raise AppException(status_code=503, code=ErrorCode.SERVICE_UNAVAILABLE, message="网页短信登录尚未开放")
        return self.settings.validate_web_login()

    def _event(self, user_id: UUID, event: str, reason: str, *, success: bool = True) -> None:
        SecurityRepository(self.session).add_login_event(
            login_event(
                principal_type="user",
                principal_id=user_id,
                identifier_digest=None,
                event_type=event,
                succeeded=success,
                reason_code=reason,
                metadata=self.metadata,
            )
        )

    def _artifacts(self, user: User, current: UserSession, refresh: str, csrf: str) -> SessionArtifacts:
        secret, _ = self.secrets()
        access, expiry = create_access_token(
            subject_id=user.id,
            session_id=current.id,
            credential_version=user.credential_version,
            audience="ckcoral-web",
            issuer=self.settings.jwt_issuer,
            secret=secret,
            ttl_seconds=self.settings.web_access_ttl_seconds,
        )
        return SessionArtifacts(
            current.id, access, refresh, csrf, expiry, current.idle_expires_at, current.absolute_expires_at
        )

    async def login(self, phone: str, challenge_id: UUID, code: str) -> tuple[User, SessionArtifacts]:
        _, key = self.secrets()
        try:
            await SmsChallenges(self.settings, self.redis, self.metadata.ip_address).consume(phone, challenge_id, code)
            async with transaction_scope(self.session):
                await self.users.lock_phone(phone)
                user = await self.users.get_by_phone(phone)
                if user is None:
                    if not self.settings.web_registration_enabled:
                        raise AppException(
                            status_code=403, code=ErrorCode.REGISTRATION_CLOSED, message="网页首次建号尚未开放"
                        )
                    user = User(
                        id=new_uuid7(),
                        username=f"sms_{new_uuid7().hex}",
                        password_hash=None,
                        phone_e164=phone,
                        phone_verified_at=datetime.now(UTC),
                        phone_verification_source="tencent_sms",
                        is_active=True,
                        credential_version=1,
                    )
                    self.users.add(user)
                    await self.session.flush()
                else:
                    locked = await self.users.lock_for_login(user.id)
                    if locked is None or not locked.phone_bound or locked.phone_e164 != phone:
                        raise web_auth_error()
                    user = locked
                if not user.is_active or user.deleted_at is not None:
                    raise AppException(status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="账户已停用")
                await CustomerAccountsService(self.session).initialize_in_open_transaction(user.id)
                now = datetime.now(UTC)
                absolute = now + timedelta(days=self.settings.session_absolute_ttl_days)
                idle = min(now + timedelta(days=self.settings.refresh_idle_ttl_days), absolute)
                csrf, raw = new_opaque_token(), new_opaque_token()
                current = UserSession(
                    id=new_uuid7(),
                    user_id=user.id,
                    family_id=new_uuid7(),
                    credential_profile="browser_cookie",
                    client_id="ckcoral-web",
                    csrf_digest=token_digest(csrf, key),
                    ip_address=self.metadata.ip_address,
                    user_agent_summary=self.metadata.user_agent_summary,
                    device_name="消费者网页",
                    last_seen_at=now,
                    idle_expires_at=idle,
                    absolute_expires_at=absolute,
                )
                self.sessions.add_web(
                    current,
                    UserRefreshToken(
                        id=new_uuid7(),
                        session_id=current.id,
                        token_digest=token_digest(raw, key),
                        issued_at=now,
                        expires_at=idle,
                    ),
                )
                self._event(user.id, "web_sms_login", "AUTHENTICATED")
                artifacts = self._artifacts(user, current, raw, csrf)
            return user, artifacts
        except AppException as error:
            await self.events.record_login(
                login_event(
                    principal_type="user",
                    principal_id=None,
                    identifier_digest=token_digest(phone, key),
                    event_type="web_sms_login",
                    succeeded=False,
                    reason_code=error.code,
                    metadata=self.metadata,
                )
            )
            raise

    async def refresh(self, raw: str, csrf: str) -> SessionArtifacts:
        _, key = self.secrets()
        digest = token_digest(raw, key)
        lock, owner = self.keys.refresh_lock(digest), str(new_uuid7())
        if not await acquire_refresh_lock(self.redis, key=lock, owner=owner):
            raise AppException(
                status_code=429, code=ErrorCode.RATE_LIMITED, message="会话刷新正在进行中", headers={"Retry-After": "1"}
            )
        terminal: ErrorCode | None = None
        result: SessionArtifacts | None = None
        try:
            async with transaction_scope(self.session):
                token = await self.sessions.get_web_refresh_for_update(digest)
                if token is None:
                    raise web_auth_error()
                current = await self.sessions.get_web(token.session_id, for_update=True)
                if (
                    current is None
                    or current.credential_profile != "browser_cookie"
                    or current.client_id != "ckcoral-web"
                ):
                    raise web_auth_error()
                if current.csrf_digest is None or not hmac.compare_digest(current.csrf_digest, token_digest(csrf, key)):
                    raise AppException(status_code=403, code=ErrorCode.CSRF_REJECTED, message="CSRF 校验失败")
                now = datetime.now(UTC)
                if token.consumed_at is not None:
                    current.revoked_at, current.revoke_reason = current.revoked_at or now, "refresh_reuse"
                    await self.sessions.revoke_web_refresh_tokens(current.id, reason="refresh_reuse", now=now)
                    self._event(current.user_id, "web_refresh_reuse", "REFRESH_REUSE_DETECTED", success=False)
                    terminal = ErrorCode.AUTH_REFRESH_REUSE_DETECTED
                elif token.revoked_at is not None or current.revoked_at is not None:
                    raise web_auth_error(ErrorCode.AUTH_SESSION_REVOKED)
                elif min(token.expires_at, current.idle_expires_at, current.absolute_expires_at) <= now:
                    current.revoked_at, current.revoke_reason = now, "expired"
                    terminal = ErrorCode.AUTH_SESSION_EXPIRED
                elif not current.user.is_active or current.user.deleted_at is not None:
                    raise AppException(status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="账户已停用")
                else:
                    next_raw = new_opaque_token()
                    idle = min(now + timedelta(days=self.settings.refresh_idle_ttl_days), current.absolute_expires_at)
                    replacement = UserRefreshToken(
                        id=new_uuid7(),
                        session_id=current.id,
                        token_digest=token_digest(next_raw, key),
                        issued_at=now,
                        expires_at=idle,
                    )
                    self.session.add(replacement)
                    await self.session.flush()
                    token.consumed_at, token.replaced_by_id = now, replacement.id
                    current.last_seen_at, current.idle_expires_at = now, idle
                    self._event(current.user_id, "web_refresh", "ROTATED")
                    result = self._artifacts(current.user, current, next_raw, csrf)
            if terminal is not None:
                raise web_auth_error(terminal)
            if result is None:
                raise RuntimeError("Browser refresh did not produce credentials")
            return result
        finally:
            await release_refresh_lock(self.redis, key=lock, owner=owner)

    async def logout(self, user_id: UUID, session_id: UUID) -> None:
        async with transaction_scope(self.session):
            current = await self.sessions.get_web(session_id, for_update=True)
            if (
                current is None
                or current.user_id != user_id
                or current.credential_profile != "browser_cookie"
                or current.client_id != "ckcoral-web"
            ):
                raise web_auth_error()
            now = datetime.now(UTC)
            current.revoked_at, current.revoke_reason = current.revoked_at or now, "logout"
            await self.sessions.revoke_web_refresh_tokens(current.id, reason="logout", now=now)
            self._event(user_id, "web_logout", "LOGGED_OUT")
