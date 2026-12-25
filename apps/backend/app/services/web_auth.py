"""消费者 Web 会话认证服务：支持用户名/手机号密码登录、香港/大陆短信注册与找回、改密及会话轮换。"""

import hmac
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.cache_keys import cache_keys
from app.core.config import Settings
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.rate_limit import acquire_refresh_lock, enforce_rate_limit, release_refresh_lock
from app.core.request_metadata import RequestMetadata
from app.core.security import PasswordManager, create_access_token, new_opaque_token, token_digest
from app.db.models import User, UserRefreshToken, UserSession
from app.db.models.ckcoral_ops import PointsRule
from app.db.models.distribution import PointsAccount, PointsLedger
from app.db.repositories import SecurityRepository, SessionRepository, UserRepository
from app.db.repositories.content_page import ContentPageRepository
from app.db.transaction import transaction_scope
from app.domains.auth.schemas import WebPasswordResetIn, WebRegisterIn
from app.services.authentication import SessionArtifacts
from app.services.customer_accounts import CustomerAccountsService
from app.services.security_events import SecurityEventWriter, login_event
from app.services.tencent_sms import SmsChallenges, SmsPurpose

_HK_LOCAL_PHONE = re.compile(r"^[0-9]{8}$")
_CN_LOCAL_PHONE = re.compile(r"^1[3-9][0-9]{9}$")
_E164_PHONE = re.compile(r"^\+(?:852[0-9]{8}|861[3-9][0-9]{9})$")


def web_auth_error(code: ErrorCode = ErrorCode.AUTH_TOKEN_INVALID) -> AppException:
    return AppException(
        status_code=401, code=code, message="登录状态已失效，请重新登录", headers={"WWW-Authenticate": "Cookie"}
    )


def _resolve_login_phone(identifier: str) -> str | None:
    cleaned = identifier.strip()
    if _E164_PHONE.fullmatch(cleaned):
        return cleaned
    if _HK_LOCAL_PHONE.fullmatch(cleaned):
        return f"+852{cleaned}"
    if _CN_LOCAL_PHONE.fullmatch(cleaned):
        return f"+86{cleaned}"
    return None


class WebAuthService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        redis: Redis | None,
        metadata: RequestMetadata,
        password_manager: PasswordManager | None = None,
        sms_http: httpx.AsyncClient | None = None,
    ) -> None:
        self.session, self.settings, self.redis, self.metadata = session, settings, redis, metadata
        self.sessions, self.users = SessionRepository(session), UserRepository(session)
        self.pages = ContentPageRepository(session)
        self.events = SecurityEventWriter(session_factory)
        self.keys = cache_keys(settings)
        self.password_manager = password_manager
        self.sms_http = sms_http

    def _require_password_manager(self) -> PasswordManager:
        if self.password_manager is None:
            raise AppException(status_code=503, code=ErrorCode.SERVICE_UNAVAILABLE, message="密码认证服务暂不可用")
        return self.password_manager

    def _session_secrets(self) -> tuple[str, str]:
        if not (self.settings.web_login_enabled or self.settings.web_password_login_enabled):
            raise AppException(status_code=503, code=ErrorCode.SERVICE_UNAVAILABLE, message="网页登录尚未开放")
        return self.settings.validate_web_session_secrets()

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
        secret, _ = self._session_secrets()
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

    def _issue_session(self, user: User, *, hmac_key: str) -> SessionArtifacts:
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
            csrf_digest=token_digest(csrf, hmac_key),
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
                token_digest=token_digest(raw, hmac_key),
                issued_at=now,
                expires_at=idle,
            ),
        )
        return self._artifacts(user, current, raw, csrf)

    async def _grant_register_points_in_open_transaction(self, user_id: UUID) -> None:
        register_rule = (
            await self.session.scalars(
                select(PointsRule).where(
                    PointsRule.code == "register",
                    PointsRule.direction == "credit",
                    PointsRule.is_active.is_(True),
                )
            )
        ).one_or_none()
        if register_rule is None or register_rule.default_points <= 0:
            return
        account = (
            await self.session.scalars(
                select(PointsAccount)
                .where(PointsAccount.user_id == user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).one()
        account.available_points += register_rule.default_points
        account.revision += 1
        self.session.add(
            PointsLedger(
                id=new_uuid7(),
                account_id=account.id,
                entry_type="grant",
                available_delta=register_rule.default_points,
                frozen_delta=0,
                debt_delta=0,
                source_type="register",
                source_id=user_id,
                rule_code=register_rule.code,
                balance_after=account.available_points,
                idempotency_key=f"register_bonus:{user_id}",
                note=register_rule.name,
            )
        )

    async def send_sms(self, phone: str, *, purpose: SmsPurpose = "login") -> UUID:
        if purpose == "register":
            if not self.settings.web_registration_enabled:
                raise AppException(
                    status_code=403, code=ErrorCode.REGISTRATION_CLOSED, message="当前暂未开放新会员注册"
                )
            existing = await self.users.get_by_phone(phone)
            if existing is not None:
                raise AppException(status_code=409, code=ErrorCode.PHONE_BINDING_CONFLICT, message="该手机号已注册")
        elif purpose == "reset_password":
            existing = await self.users.get_by_phone(phone)
            if existing is None or existing.deleted_at is not None:
                raise AppException(status_code=404, code=ErrorCode.USER_NOT_FOUND, message="该手机号尚未登记会员账号")
            if not existing.is_active:
                raise AppException(
                    status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="账户已停用，请联系客服"
                )
        return await SmsChallenges(self.settings, self.redis, self.metadata.ip_address, self.sms_http).send(
            phone, purpose=purpose
        )

    async def register(self, payload: WebRegisterIn) -> tuple[User, SessionArtifacts]:
        _, key = self.secrets()
        if not self.settings.web_registration_enabled:
            raise AppException(status_code=403, code=ErrorCode.REGISTRATION_CLOSED, message="当前暂未开放新会员注册")
        if not payload.agreed_terms:
            raise AppException(status_code=422, code=ErrorCode.VALIDATION_ERROR, message="请先阅读并同意注册服务协议")
        manager = self._require_password_manager()
        try:
            await SmsChallenges(self.settings, self.redis, self.metadata.ip_address).consume(
                payload.phone, payload.challenge_id, payload.code, purpose="register"
            )
            password_hash = await manager.hash(payload.password)
            async with transaction_scope(self.session):
                terms_page = await self.pages.get_by_slug("term")
                if terms_page is None or not terms_page.is_active:
                    raise AppException(
                        status_code=503,
                        code=ErrorCode.TERMS_PAGE_UNAVAILABLE,
                        message="注册协议尚未配置或未启用，暂不可注册",
                    )
                if payload.agreed_terms_version is not None and payload.agreed_terms_version != terms_page.version:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.STATE_CONFLICT,
                        message="注册协议已更新，请重新阅读最新版协议后再提交",
                    )
                await self.users.lock_phone(payload.phone)
                if await self.users.get_by_phone(payload.phone) is not None:
                    raise AppException(status_code=409, code=ErrorCode.PHONE_BINDING_CONFLICT, message="该手机号已注册")
                if await self.users.get_by_username(payload.username) is not None:
                    raise AppException(
                        status_code=409, code=ErrorCode.USER_USERNAME_CONFLICT, message="该用户名已被使用"
                    )
                now = datetime.now(UTC)
                user = User(
                    id=new_uuid7(),
                    username=payload.username,
                    display_name=payload.username,
                    password_hash=password_hash,
                    phone_e164=payload.phone,
                    phone_verified_at=now,
                    phone_verification_source="tencent_sms",
                    is_active=True,
                    credential_version=1,
                    agreed_terms_version=terms_page.version,
                    agreed_terms_at=now,
                )
                self.users.add(user)
                try:
                    await self.session.flush()
                except IntegrityError as exc:
                    raise AppException(
                        status_code=409,
                        code=ErrorCode.STATE_CONFLICT,
                        message="用户名或手机号已被使用",
                    ) from exc
                await CustomerAccountsService(self.session).initialize_in_open_transaction(user.id)
                await self._grant_register_points_in_open_transaction(user.id)
                artifacts = self._issue_session(user, hmac_key=key)
                self._event(user.id, "web_password_register", "REGISTERED")
            return user, artifacts
        except AppException as error:
            await self.events.record_login(
                login_event(
                    principal_type="user",
                    principal_id=None,
                    identifier_digest=token_digest(payload.phone, key),
                    event_type="web_password_register",
                    succeeded=False,
                    reason_code=error.code,
                    metadata=self.metadata,
                )
            )
            raise

    async def login_with_password(self, identifier: str, password: str) -> tuple[User, SessionArtifacts]:
        if not self.settings.web_password_login_enabled:
            raise AppException(status_code=503, code=ErrorCode.SERVICE_UNAVAILABLE, message="密码登录尚未开放")
        _, key = self._session_secrets()
        manager = self._require_password_manager()
        normalized_phone = _resolve_login_phone(identifier)
        canonical_id = normalized_phone if normalized_phone is not None else identifier.strip().lower()
        id_digest = token_digest(canonical_id, key)
        if self.redis is not None:
            await enforce_rate_limit(
                self.redis,
                key=self.keys.login_identifier(f"web-pwd:{id_digest}"),
                limit=self.settings.web_login_limit,
                window_seconds=self.settings.login_window_seconds,
            )
            await enforce_rate_limit(
                self.redis,
                key=self.keys.login_ip(f"web-pwd:{token_digest(self.metadata.ip_address or 'unknown', key)}"),
                limit=self.settings.web_login_limit * 3,
                window_seconds=self.settings.login_window_seconds,
            )
        try:
            candidate = (
                await self.users.get_by_phone(normalized_phone)
                if normalized_phone is not None
                else await self.users.get_by_username(canonical_id)
            )
            if candidate is None or candidate.deleted_at is not None or not candidate.password_hash:
                await manager.verify_unknown_user(password)
                raise AppException(status_code=401, code=ErrorCode.AUTH_INVALID_CREDENTIALS, message="账号或密码错误")
            if not candidate.is_active:
                await manager.verify_unknown_user(password)
                raise AppException(status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="账户已停用")
            matched, updated_hash = await manager.verify_and_update(password, candidate.password_hash)
            if not matched:
                raise AppException(status_code=401, code=ErrorCode.AUTH_INVALID_CREDENTIALS, message="账号或密码错误")
            async with transaction_scope(self.session):
                user = await self.users.lock_for_login(candidate.id)
                if user is None or user.deleted_at is not None:
                    raise AppException(
                        status_code=401, code=ErrorCode.AUTH_INVALID_CREDENTIALS, message="账号或密码错误"
                    )
                if not user.is_active:
                    raise AppException(status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="账户已停用")
                if updated_hash:
                    user.password_hash = updated_hash
                await CustomerAccountsService(self.session).initialize_in_open_transaction(user.id)
                artifacts = self._issue_session(user, hmac_key=key)
                self._event(user.id, "web_password_login", "AUTHENTICATED")
            return user, artifacts
        except AppException as error:
            await self.events.record_login(
                login_event(
                    principal_type="user",
                    principal_id=None,
                    identifier_digest=id_digest,
                    event_type="web_password_login",
                    succeeded=False,
                    reason_code=error.code,
                    metadata=self.metadata,
                )
            )
            raise

    async def reset_password(self, payload: WebPasswordResetIn) -> None:
        _, key = self.secrets()
        manager = self._require_password_manager()
        try:
            await SmsChallenges(self.settings, self.redis, self.metadata.ip_address).consume(
                payload.phone, payload.challenge_id, payload.code, purpose="reset_password"
            )
            new_hash = await manager.hash(payload.new_password)
            async with transaction_scope(self.session):
                await self.users.lock_phone(payload.phone)
                user = await self.users.get_by_phone(payload.phone)
                if user is None or user.deleted_at is not None:
                    raise AppException(
                        status_code=404, code=ErrorCode.USER_NOT_FOUND, message="该手机号尚未登记会员账号"
                    )
                locked = await self.users.get(user.id, for_update=True)
                if locked is None or locked.deleted_at is not None:
                    raise AppException(status_code=404, code=ErrorCode.USER_NOT_FOUND, message="会员账号不存在")
                if not locked.is_active:
                    raise AppException(status_code=403, code=ErrorCode.AUTH_ACCOUNT_DISABLED, message="账户已停用")
                locked.password_hash = new_hash
                locked.credential_version += 1
                await self.sessions.revoke_web_for_user(locked.id, reason="password_reset")
                self._event(locked.id, "web_password_reset", "PASSWORD_RESET")
        except AppException as error:
            await self.events.record_login(
                login_event(
                    principal_type="user",
                    principal_id=None,
                    identifier_digest=token_digest(payload.phone, key),
                    event_type="web_password_reset",
                    succeeded=False,
                    reason_code=error.code,
                    metadata=self.metadata,
                )
            )
            raise

    async def change_password(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        current_password: str,
        new_password: str,
    ) -> SessionArtifacts:
        _, key = self._session_secrets()
        manager = self._require_password_manager()
        existing = await self.users.get(user_id)
        if existing is None or existing.deleted_at is not None:
            raise web_auth_error()
        if not existing.password_hash or not await manager.verify(current_password, existing.password_hash):
            raise AppException(status_code=401, code=ErrorCode.AUTH_INVALID_CREDENTIALS, message="当前密码错误")
        new_hash = await manager.hash(new_password)
        new_refresh = new_opaque_token()
        new_csrf = new_opaque_token()
        now = datetime.now(UTC)
        async with transaction_scope(self.session):
            locked = await self.users.get(user_id, for_update=True)
            current = await self.sessions.get_web(session_id, for_update=True)
            if (
                locked is None
                or locked.deleted_at is not None
                or not locked.is_active
                or current is None
                or current.revoked_at is not None
                or current.user_id != user_id
                or current.credential_profile != "browser_cookie"
                or current.client_id != "ckcoral-web"
            ):
                raise web_auth_error(ErrorCode.AUTH_SESSION_REVOKED)
            if not locked.password_hash or not await manager.verify(current_password, locked.password_hash):
                raise AppException(status_code=401, code=ErrorCode.AUTH_INVALID_CREDENTIALS, message="当前密码错误")
            locked.password_hash = new_hash
            locked.credential_version += 1
            await self.sessions.revoke_web_for_user(locked.id, reason="password_changed", except_id=current.id)
            await self.sessions.revoke_web_refresh_tokens(current.id, reason="password_changed", now=now)
            idle = min(now + timedelta(days=self.settings.refresh_idle_ttl_days), current.absolute_expires_at)
            current.csrf_digest = token_digest(new_csrf, key)
            current.last_seen_at = now
            current.idle_expires_at = idle
            self.session.add(
                UserRefreshToken(
                    id=new_uuid7(),
                    session_id=current.id,
                    token_digest=token_digest(new_refresh, key),
                    issued_at=now,
                    expires_at=idle,
                )
            )
            self._event(locked.id, "web_password_change", "PASSWORD_CHANGED")
            return self._artifacts(locked, current, new_refresh, new_csrf)

    async def login(self, phone: str, challenge_id: UUID, code: str) -> tuple[User, SessionArtifacts]:
        _, key = self.secrets()
        try:
            await SmsChallenges(self.settings, self.redis, self.metadata.ip_address).consume(
                phone, challenge_id, code, purpose="login"
            )
            async with transaction_scope(self.session):
                await self.users.lock_phone(phone)
                user = await self.users.get_by_phone(phone)
                is_new_user = user is None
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
                if is_new_user:
                    await self._grant_register_points_in_open_transaction(user.id)
                artifacts = self._issue_session(user, hmac_key=key)
                self._event(user.id, "web_sms_login", "AUTHENTICATED")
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
        _, key = self._session_secrets()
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
