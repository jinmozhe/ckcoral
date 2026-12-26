"""后端标准 UTC 时间工具模块。

全后端统一约定：
1. 数据库统一采用 PostgreSQL TIMESTAMPTZ 并锁定会话时区为 UTC。
2. 业务层与接口层统一处理 timezone-aware UTC 时间，拒绝静默接受无时区时间。
3. 手动序列化时间字符串时统一使用标准 ISO 8601 UTC（以 Z 结尾）。
"""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator


def utc_now() -> datetime:
    """返回当前 UTC 带时区时间。"""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """校验时间必须带有明确时区信息，并统一转换为 UTC。"""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("时间字段必须包含明确时区信息，禁止传入无时区时间")
    return value.astimezone(UTC)


def format_utc_iso(value: datetime) -> str:
    """将带时区时间统一格式化为标准 ISO 8601 UTC 字符串（末尾固定为 Z）。"""
    normalized = ensure_utc(value)
    return normalized.isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[datetime, AfterValidator(ensure_utc)]

__all__ = ["UTCDateTime", "ensure_utc", "format_utc_iso", "utc_now"]
