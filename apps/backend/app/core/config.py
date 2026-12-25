from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test", "production"]
RedisMode = Literal["disabled", "required"]
RequestLogMode = Literal["disabled", "metadata"]
UploadStorageDriver = Literal["local"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    project_name: str = Field(default="ckcoral Backend", validation_alias="PROJECT_NAME")
    environment: Environment = Field(default="local", validation_alias="ENVIRONMENT")
    debug: bool = Field(default=False, validation_alias="DEBUG")
    api_v1_str: str = Field(default="/api/v1", validation_alias="API_V1_STR")
    database_url: str | None = Field(default=None, validation_alias="DATABASE_URL")
    test_database_url: str | None = Field(default=None, validation_alias="TEST_DATABASE_URL")
    redis_mode: RedisMode = Field(default="required", validation_alias="REDIS_MODE")
    redis_url: str | None = Field(default=None, validation_alias="REDIS_URL")
    test_redis_url: str | None = Field(default=None, validation_alias="TEST_REDIS_URL")
    web_origins: list[str] = Field(
        default_factory=lambda: ["https://miniapp.invalid"],
        validation_alias="WEB_ORIGINS",
    )
    admin_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3001"],
        validation_alias="ADMIN_ORIGINS",
    )
    trusted_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"],
        validation_alias="TRUSTED_HOSTS",
    )
    trusted_proxy_cidrs: list[str] = Field(default_factory=list, validation_alias="TRUSTED_PROXY_CIDRS")
    force_https: bool = Field(default=False, validation_alias="FORCE_HTTPS")
    api_docs_enabled: bool | None = Field(default=None, validation_alias="API_DOCS_ENABLED")
    release_version: str | None = Field(default=None, validation_alias="RELEASE_VERSION")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    log_file_enabled: bool = Field(default=True, validation_alias="LOG_FILE_ENABLED")
    log_file_path: str | None = Field(
        default="logs/app_{time:YYYY-MM-DD}.log",
        validation_alias="LOG_FILE_PATH",
    )
    log_file_rotation: str = Field(default="50 MB", validation_alias="LOG_FILE_ROTATION")
    log_file_retention: str = Field(default="10 days", validation_alias="LOG_FILE_RETENTION")
    db_pool_size: int = Field(default=5, validation_alias="DB_POOL_SIZE", ge=1, le=50)
    db_max_overflow: int = Field(default=5, validation_alias="DB_MAX_OVERFLOW", ge=0, le=50)
    db_pool_timeout: float = Field(default=5.0, validation_alias="DB_POOL_TIMEOUT", gt=0, le=60)
    db_lock_timeout: float = Field(default=5.0, validation_alias="DB_LOCK_TIMEOUT", gt=0, le=60)
    dependency_timeout: float = Field(default=2.0, validation_alias="DEPENDENCY_TIMEOUT", gt=0, le=30)
    jwt_issuer: str = Field(default="ckcoral", validation_alias="JWT_ISSUER", min_length=3, max_length=128)
    web_jwt_secret: str | None = Field(default=None, validation_alias="WEB_JWT_SECRET")
    admin_jwt_secret: str | None = Field(default=None, validation_alias="ADMIN_JWT_SECRET")
    web_token_hmac_key: str | None = Field(default=None, validation_alias="WEB_TOKEN_HMAC_KEY")
    admin_token_hmac_key: str | None = Field(default=None, validation_alias="ADMIN_TOKEN_HMAC_KEY")
    miniapp_login_enabled: bool = Field(default=False, validation_alias="MINIAPP_LOGIN_ENABLED")
    web_login_enabled: bool = Field(default=False, validation_alias="WEB_LOGIN_ENABLED")
    web_registration_enabled: bool = Field(default=False, validation_alias="WEB_REGISTRATION_ENABLED")
    web_password_login_enabled: bool = Field(default=True, validation_alias="WEB_PASSWORD_LOGIN_ENABLED")
    web_require_login_for_catalog: bool = Field(default=False, validation_alias="WEB_REQUIRE_LOGIN_FOR_CATALOG")
    tencent_sms_secret_id: str = Field(default="", validation_alias="TENCENT_SMS_SECRET_ID", repr=False)
    tencent_sms_secret_key: str = Field(default="", validation_alias="TENCENT_SMS_SECRET_KEY", repr=False)
    tencent_sms_app_id: str = Field(default="", validation_alias="TENCENT_SMS_APP_ID")
    tencent_sms_sign_name: str = Field(default="", validation_alias="TENCENT_SMS_SIGN_NAME")
    tencent_sms_template_id: str = Field(default="", validation_alias="TENCENT_SMS_TEMPLATE_ID")
    tencent_sms_region: str = Field(default="ap-guangzhou", validation_alias="TENCENT_SMS_REGION")
    support_phone: str | None = Field(
        default=None, validation_alias="SUPPORT_PHONE", pattern=r"^\+?[0-9][0-9 -]{4,29}$"
    )
    support_email: str | None = Field(
        default=None, validation_alias="SUPPORT_EMAIL", max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$"
    )
    wechat_app_id: str | None = Field(default=None, validation_alias="WECHAT_APP_ID")
    wechat_union_scope_id: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$", validation_alias="WECHAT_UNION_SCOPE_ID"
    )
    wechat_app_secret: str | None = Field(default=None, validation_alias="WECHAT_APP_SECRET", repr=False)
    wechat_pay_enabled: bool = Field(default=False, validation_alias="WECHAT_PAY_ENABLED")
    wechat_web_pay_enabled: bool = Field(default=False, validation_alias="WECHAT_WEB_PAY_ENABLED")
    wechat_web_app_id: str = Field(default="", validation_alias="WECHAT_WEB_APP_ID")
    wechat_shipping_enabled: bool = Field(default=False, validation_alias="WECHAT_SHIPPING_ENABLED")
    wechat_shipping_carriers: dict[str, str] = Field(default_factory=dict, validation_alias="WECHAT_SHIPPING_CARRIERS")
    wechat_pay_recovery_enabled: bool = Field(default=False, validation_alias="WECHAT_PAY_RECOVERY_ENABLED")
    wechat_pay_mch_id: str = Field(default="", validation_alias="WECHAT_PAY_MCH_ID")
    wechat_pay_merchant_serial_no: str = Field(default="", validation_alias="WECHAT_PAY_MERCHANT_SERIAL_NO")
    wechat_pay_private_key_path: str = Field(default="", validation_alias="WECHAT_PAY_PRIVATE_KEY_PATH", repr=False)
    wechat_pay_api_v3_key: str = Field(default="", validation_alias="WECHAT_PAY_API_V3_KEY", repr=False)
    wechat_pay_public_key_id: str = Field(default="", validation_alias="WECHAT_PAY_PUBLIC_KEY_ID")
    wechat_pay_public_key_path: str = Field(default="", validation_alias="WECHAT_PAY_PUBLIC_KEY_PATH")
    wechat_pay_notify_url: str = Field(default="", validation_alias="WECHAT_PAY_NOTIFY_URL")
    wechat_pay_refund_notify_url: str = Field(default="", validation_alias="WECHAT_PAY_REFUND_NOTIFY_URL")
    wechat_pay_config_version: str = Field(default="", validation_alias="WECHAT_PAY_CONFIG_VERSION", max_length=64)
    miniapp_jwt_secret: str | None = Field(default=None, validation_alias="MINIAPP_JWT_SECRET", repr=False)
    miniapp_token_hmac_key: str | None = Field(default=None, validation_alias="MINIAPP_TOKEN_HMAC_KEY", repr=False)
    auth_cookie_secure: bool = Field(default=False, validation_alias="AUTH_COOKIE_SECURE")
    web_access_ttl_seconds: int = Field(default=900, validation_alias="WEB_ACCESS_TTL_SECONDS", ge=300, le=1800)
    admin_access_ttl_seconds: int = Field(
        default=600,
        validation_alias="ADMIN_ACCESS_TTL_SECONDS",
        ge=300,
        le=900,
    )
    refresh_idle_ttl_days: int = Field(default=7, validation_alias="REFRESH_IDLE_TTL_DAYS", ge=1, le=14)
    session_absolute_ttl_days: int = Field(default=30, validation_alias="SESSION_ABSOLUTE_TTL_DAYS", ge=2, le=90)
    session_retention_days: int = Field(default=30, validation_alias="SESSION_RETENTION_DAYS", ge=1, le=365)
    password_hash_concurrency: int = Field(default=4, validation_alias="PASSWORD_HASH_CONCURRENCY", ge=1, le=16)
    request_log_mode: RequestLogMode = Field(default="disabled", validation_alias="REQUEST_LOG_MODE")
    security_event_retention_days: int = Field(
        default=180,
        validation_alias="SECURITY_EVENT_RETENTION_DAYS",
        ge=30,
        le=3650,
    )
    request_log_retention_days: int = Field(
        default=30,
        validation_alias="REQUEST_LOG_RETENTION_DAYS",
        ge=1,
        le=365,
    )
    request_log_stream_maxlen: int = Field(
        default=10000,
        validation_alias="REQUEST_LOG_STREAM_MAXLEN",
        ge=1000,
        le=1000000,
    )
    web_login_limit: int = Field(default=10, validation_alias="WEB_LOGIN_LIMIT", ge=1, le=100)
    admin_login_limit: int = Field(default=5, validation_alias="ADMIN_LOGIN_LIMIT", ge=1, le=20)
    login_window_seconds: int = Field(default=900, validation_alias="LOGIN_WINDOW_SECONDS", ge=60, le=3600)
    upload_storage_driver: UploadStorageDriver = Field(
        default="local",
        validation_alias="UPLOAD_STORAGE_DRIVER",
    )
    upload_local_root: Path = Field(default=Path("uploads"), validation_alias="UPLOAD_LOCAL_ROOT")
    upload_base_url: str = Field(default="/static/uploads", validation_alias="UPLOAD_BASE_URL")
    upload_max_file_size_mb: int = Field(
        default=50,
        validation_alias="UPLOAD_MAX_FILE_SIZE_MB",
        ge=1,
        le=100,
    )
    upload_allowed_extensions: str = Field(
        default="jpg,jpeg,png,webp,gif,mp4,webm,pdf,doc,docx,xls,xlsx,zip",
        validation_alias="UPLOAD_ALLOWED_EXTENSIONS",
    )
    upload_io_concurrency: int = Field(
        default=4,
        validation_alias="UPLOAD_IO_CONCURRENCY",
        ge=1,
        le=16,
    )
    settings_media_root: Path = Field(default=Path("settings-media"), validation_alias="SETTINGS_MEDIA_ROOT")
    settings_media_base_url: str = Field(default="/static/settings", validation_alias="SETTINGS_MEDIA_BASE_URL")

    @field_validator("api_v1_str")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        if not value.startswith("/") or value.endswith("/"):
            raise ValueError("API_V1_STR must start with / and must not end with /")
        return value

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL must be a supported standard logging level")
        return level

    @field_validator("upload_base_url", "settings_media_base_url")
    @classmethod
    def validate_upload_base_url(cls, value: str) -> str:
        if not value.startswith("/") or value == "/" or value.endswith("/"):
            raise ValueError("public media base URLs must be absolute paths without a trailing slash")
        if ".." in value.split("/"):
            raise ValueError("public media base URLs must not contain parent path segments")
        return value

    @field_validator("upload_local_root", "settings_media_root")
    @classmethod
    def validate_upload_local_root(cls, value: Path) -> Path:
        if not str(value).strip():
            raise ValueError("local media roots must not be empty")
        return value

    @field_validator("upload_allowed_extensions")
    @classmethod
    def validate_upload_allowed_extensions(cls, value: str) -> str:
        extensions = [item.strip().lower().removeprefix(".") for item in value.split(",")]
        if not extensions or any(not item or not item.isascii() or not item.isalnum() for item in extensions):
            raise ValueError("UPLOAD_ALLOWED_EXTENSIONS must be a comma-separated extension list")
        if "svg" in extensions:
            raise ValueError("UPLOAD_ALLOWED_EXTENSIONS must not include SVG")
        return ",".join(dict.fromkeys(extensions))

    @field_validator("web_origins", "admin_origins")
    @classmethod
    def normalize_browser_origins(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            origin = value[:-1] if value.endswith("/") else value
            parsed = urlsplit(origin)
            try:
                port = parsed.port
            except ValueError as exc:
                raise ValueError("browser origins must use valid ports") from exc
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.hostname == "*":
                raise ValueError("browser origins must use explicit http(s) hosts")
            if parsed.username is not None or parsed.password is not None:
                raise ValueError("browser origins must not contain user information")
            if parsed.path or parsed.query or parsed.fragment:
                raise ValueError("browser origins must be absolute http(s) origins without paths")
            if port is None and parsed.netloc.endswith(":"):
                raise ValueError("browser origins must use valid ports")
            normalized.append(origin)
        return list(dict.fromkeys(normalized))

    def validate_runtime(self) -> None:
        self.validate_database_runtime()
        self.validate_wechat_pay()
        upload_root = self.upload_local_root.resolve()
        settings_root = self.settings_media_root.resolve()
        if (
            upload_root == settings_root
            or upload_root.is_relative_to(settings_root)
            or settings_root.is_relative_to(upload_root)
        ):
            raise ValueError("UPLOAD_LOCAL_ROOT and SETTINGS_MEDIA_ROOT must be separate sibling trees")
        upload_url = self.upload_base_url.rstrip("/") + "/"
        settings_url = self.settings_media_base_url.rstrip("/") + "/"
        if upload_url.startswith(settings_url) or settings_url.startswith(upload_url):
            raise ValueError("UPLOAD_BASE_URL and SETTINGS_MEDIA_BASE_URL must not overlap")
        if self.redis_mode != "required":
            raise ValueError("REDIS_MODE must be 'required' while authentication is enabled")
        if self.redis_url is None:
            raise ValueError("REDIS_URL is required when REDIS_MODE=required")
        if urlsplit(self.redis_url).scheme not in {"redis", "rediss"}:
            raise ValueError("REDIS_URL must use redis or rediss")
        if self.environment == "test":
            if self.test_redis_url is None:
                raise ValueError("TEST_REDIS_URL is required in test environment")
            if self.redis_url != self.test_redis_url:
                raise ValueError("REDIS_URL must match TEST_REDIS_URL in test environment")
        self._validate_authentication_secrets()
        if self.web_login_enabled:
            self.validate_web_login()
        if self.miniapp_login_enabled:
            self.miniapp_secrets()
            import re

            if self.wechat_app_id is None or re.fullmatch(r"wx[0-9a-zA-Z]{16}", self.wechat_app_id) is None:
                raise ValueError("WECHAT_APP_ID must be an explicit WeChat application identifier")
            if self.wechat_app_secret is None or len(self.wechat_app_secret) < 32:
                raise ValueError("WECHAT_APP_SECRET is required when MINIAPP_LOGIN_ENABLED=true")
            if any(
                marker in self.wechat_app_secret.lower()
                for marker in {"replace_with", "change_me", "example", "placeholder"}
            ):
                raise ValueError("WECHAT_APP_SECRET must not use a template value")
        self._validate_trusted_proxy_cidrs()
        self._validate_browser_origins()
        if self.session_absolute_ttl_days <= self.refresh_idle_ttl_days:
            raise ValueError("SESSION_ABSOLUTE_TTL_DAYS must be greater than REFRESH_IDLE_TTL_DAYS")
        if self.environment == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if self.api_docs_enabled is True:
                raise ValueError("API_DOCS_ENABLED must remain false in production unless explicitly reviewed")
            if not self.release_version:
                raise ValueError("RELEASE_VERSION is required in production")
            if not self.trusted_hosts or "*" in self.trusted_hosts:
                raise ValueError("TRUSTED_HOSTS must be explicit in production")
            if not self.auth_cookie_secure:
                raise ValueError("AUTH_COOKIE_SECURE must be true in production")
            if not self.trusted_proxy_cidrs:
                raise ValueError("TRUSTED_PROXY_CIDRS must be explicit in production")

    @property
    def wechat_pay_active(self) -> bool:
        return self.wechat_pay_enabled or self.wechat_web_pay_enabled or self.wechat_pay_recovery_enabled

    def validate_wechat_pay(self) -> None:
        if self.wechat_shipping_enabled and (not self.wechat_app_secret or not self.wechat_pay_active):
            raise ValueError("WeChat shipping requires app credentials and payment recovery")
        if self.wechat_shipping_enabled:
            if len(self.wechat_app_secret or "") < 32 or any(
                marker in (self.wechat_app_secret or "").lower()
                for marker in {"replace_with", "change_me", "example", "placeholder"}
            ):
                raise ValueError("WeChat shipping requires a real application secret")
            if any(not name.strip() or not code.strip() for name, code in self.wechat_shipping_carriers.items()):
                raise ValueError("WeChat shipping carrier mappings must not be empty")
        if not self.wechat_pay_active:
            return
        import re

        if self.wechat_web_pay_enabled and re.fullmatch(r"wx[0-9a-zA-Z]{16}", self.wechat_web_app_id) is None:
            raise ValueError("Web WeChat Pay requires WECHAT_WEB_APP_ID")
        if (self.wechat_pay_enabled or self.wechat_shipping_enabled) and (
            not self.wechat_app_id or re.fullmatch(r"wx[0-9a-zA-Z]{16}", self.wechat_app_id) is None
        ):
            raise ValueError("WeChat Pay requires WECHAT_APP_ID")
        if self.wechat_pay_recovery_enabled and not (self.wechat_app_id or self.wechat_web_app_id):
            raise ValueError("WeChat Pay recovery requires an application id")
        if re.fullmatch(r"[0-9]{6,20}", self.wechat_pay_mch_id) is None:
            raise ValueError("WeChat Pay requires an explicit merchant id")
        if re.fullmatch(r"[0-9a-fA-F]{1,64}", self.wechat_pay_merchant_serial_no) is None:
            raise ValueError("WeChat Pay requires a merchant certificate serial number")
        if not self.wechat_pay_config_version or len(self.wechat_pay_api_v3_key.encode()) != 32:
            raise ValueError("WeChat Pay requires a config version and a 32-byte APIv3 key")
        if not self.wechat_pay_api_v3_key.isascii() or any(
            marker in self.wechat_pay_api_v3_key.lower()
            for marker in {"replace_with", "change_me", "example", "placeholder"}
        ):
            raise ValueError("WeChat Pay APIv3 key must be ASCII and must not use a template value")
        if not self.wechat_pay_public_key_id.startswith("PUB_KEY_ID_"):
            raise ValueError("WeChat Pay only supports explicitly configured public key mode")
        if not self.wechat_pay_private_key_path or not self.wechat_pay_public_key_path:
            raise ValueError("WeChat Pay requires private and public key file paths")
        for filename in (self.wechat_pay_private_key_path, self.wechat_pay_public_key_path):
            key_path = Path(filename).resolve()
            if any(
                key_path.is_relative_to(root.resolve()) for root in (self.upload_local_root, self.settings_media_root)
            ):
                raise ValueError("WeChat Pay keys must be stored outside public media directories")
        for url, suffix in (
            (self.wechat_pay_notify_url, "/payments/wechat/notify"),
            (self.wechat_pay_refund_notify_url, "/refunds/wechat/notify"),
        ):
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.path != self.api_v1_str + suffix
            ):
                raise ValueError("WeChat Pay requires explicit HTTPS callback URLs with the configured API paths")

    def validate_database_runtime(self) -> None:
        if self.database_url is None:
            raise ValueError("DATABASE_URL is required")
        self._validate_database_url(self.database_url, "DATABASE_URL")
        if self.environment == "test":
            if self.test_database_url is None:
                raise ValueError("TEST_DATABASE_URL is required in test environment")
            self._validate_database_url(self.test_database_url, "TEST_DATABASE_URL")
            if self.database_url != self.test_database_url:
                raise ValueError("DATABASE_URL must match TEST_DATABASE_URL in test environment")
            database_name = urlsplit(self.test_database_url).path.removeprefix("/")
            if not database_name.endswith("_test"):
                raise ValueError("TEST_DATABASE_URL database name must end with _test")

    def _validate_authentication_secrets(self) -> None:
        named_values = {
            "WEB_JWT_SECRET": self.web_jwt_secret,
            "ADMIN_JWT_SECRET": self.admin_jwt_secret,
            "WEB_TOKEN_HMAC_KEY": self.web_token_hmac_key,
            "ADMIN_TOKEN_HMAC_KEY": self.admin_token_hmac_key,
        }
        values: list[str] = []
        for name, value in named_values.items():
            if value is None or len(value.encode("utf-8")) < 32:
                raise ValueError(f"{name} must contain at least 32 UTF-8 bytes")
            lowered = value.lower()
            if any(marker in lowered for marker in {"replace_with", "change_me", "example", "placeholder"}):
                raise ValueError(f"{name} must not use a template value")
            values.append(value)
        if len(set(values)) != len(values):
            raise ValueError("JWT and token HMAC keys must all be different")

    def _validate_trusted_proxy_cidrs(self) -> None:
        import ipaddress

        for value in self.trusted_proxy_cidrs:
            try:
                ipaddress.ip_network(value, strict=False)
            except ValueError as exc:
                raise ValueError(f"TRUSTED_PROXY_CIDRS contains an invalid network: {value}") from exc

    def _validate_browser_origins(self) -> None:
        if not self.web_origins:
            raise ValueError("WEB_ORIGINS must contain at least one explicit origin")
        if not self.admin_origins:
            raise ValueError("ADMIN_ORIGINS must contain at least one explicit origin")
        overlap = set(self.web_origins) & set(self.admin_origins)
        if overlap:
            raise ValueError("WEB_ORIGINS and ADMIN_ORIGINS must not overlap")

    @property
    def cors_origins(self) -> list[str]:
        return [*self.web_origins, *self.admin_origins]

    def authentication_secrets(self) -> tuple[str, str, str, str]:
        self._validate_authentication_secrets()
        # 使用显式检查而非 assert，确保在 python -O 优化模式下仍能正确验证
        if self.web_jwt_secret is None:
            raise RuntimeError("web_jwt_secret must not be None after validation")
        if self.admin_jwt_secret is None:
            raise RuntimeError("admin_jwt_secret must not be None after validation")
        if self.web_token_hmac_key is None:
            raise RuntimeError("web_token_hmac_key must not be None after validation")
        if self.admin_token_hmac_key is None:
            raise RuntimeError("admin_token_hmac_key must not be None after validation")
        return (
            self.web_jwt_secret,
            self.admin_jwt_secret,
            self.web_token_hmac_key,
            self.admin_token_hmac_key,
        )

    def validate_web_session_secrets(self) -> tuple[str, str]:
        if (
            not self.web_jwt_secret
            or len(self.web_jwt_secret) < 32
            or not self.web_token_hmac_key
            or len(self.web_token_hmac_key) < 32
        ):
            raise ValueError("Enabled Web login requires independent Web authentication secrets")
        return self.web_jwt_secret, self.web_token_hmac_key

    def validate_web_login(self) -> tuple[str, str]:
        values = (
            self.tencent_sms_secret_id,
            self.tencent_sms_secret_key,
            self.tencent_sms_app_id,
            self.tencent_sms_sign_name,
            self.tencent_sms_template_id,
            self.tencent_sms_region,
        )
        if not all(values):
            raise ValueError("Enabled Web login requires complete Tencent SMS configuration")
        return self.validate_web_session_secrets()

    def miniapp_secrets(self) -> tuple[str, str]:
        values = (self.miniapp_jwt_secret, self.miniapp_token_hmac_key)
        for value in values:
            if value is None or len(value.encode("utf-8")) < 32:
                raise ValueError("Consumer JWT and HMAC keys must contain at least 32 UTF-8 bytes")
            if any(marker in value.lower() for marker in {"replace_with", "change_me", "example", "placeholder"}):
                raise ValueError("Consumer keys must not use template values")
        jwt_key, hmac_key = values
        if jwt_key is None or hmac_key is None:
            raise RuntimeError("Consumer keys were not validated")
        if jwt_key == hmac_key or any(value in self.authentication_secrets() for value in (jwt_key, hmac_key)):
            raise ValueError("Consumer keys must be independent from each other and Browser keys")
        return jwt_key, hmac_key

    @property
    def allowed_upload_extensions(self) -> frozenset[str]:
        return frozenset(self.upload_allowed_extensions.split(","))

    @staticmethod
    def _validate_database_url(value: str, name: str) -> None:
        parsed = urlsplit(value)
        if parsed.scheme != "postgresql+asyncpg" or not parsed.hostname or not parsed.path:
            raise ValueError(f"{name} must be a postgresql+asyncpg URL")
        if parsed.path == "/" or parsed.path == "":
            raise ValueError(f"{name} must include a database name")

    @property
    def docs_url(self) -> str | None:
        enabled = self.api_docs_enabled
        if enabled is None:
            enabled = self.environment in {"local", "test"}
        return "/docs" if enabled else None

    @property
    def redoc_url(self) -> str | None:
        return "/redoc" if self.docs_url is not None else None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
