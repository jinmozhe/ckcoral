"""后端标准 UTC 时间工具与序列化行为单元测试。"""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from app.core.datetime_utils import UTCDateTime, ensure_utc, format_utc_iso, utc_now


class _SamplePayload(BaseModel):
    occurred_at: UTCDateTime


def test_utc_now_is_timezone_aware_utc() -> None:
    now = utc_now()
    assert now.tzinfo is UTC


def test_ensure_utc_converts_offset_and_rejects_naive() -> None:
    hk_time = datetime(2026, 12, 26, 10, 54, 25, tzinfo=timezone(timedelta(hours=8)))
    converted = ensure_utc(hk_time)
    assert converted == datetime(2026, 12, 26, 2, 54, 25, tzinfo=UTC)
    assert converted.tzinfo is UTC

    with pytest.raises(ValueError, match="明确时区信息"):
        ensure_utc(datetime(2026, 12, 26, 10, 54, 25))


def test_format_utc_iso_always_uses_z_suffix() -> None:
    hk_time = datetime(2026, 12, 26, 10, 54, 25, tzinfo=timezone(timedelta(hours=8)))
    assert format_utc_iso(hk_time) == "2026-12-26T02:54:25Z"

    utc_with_micro = datetime(2026, 12, 26, 2, 54, 25, 123456, tzinfo=UTC)
    assert format_utc_iso(utc_with_micro) == "2026-12-26T02:54:25.123456Z"


def test_pydantic_utc_datetime_normalizes_and_serializes_as_z() -> None:
    payload = _SamplePayload(occurred_at=datetime(2026, 12, 26, 10, 54, 25, tzinfo=timezone(timedelta(hours=8))))
    assert payload.occurred_at.tzinfo is UTC
    assert payload.model_dump_json() == '{"occurred_at":"2026-12-26T02:54:25Z"}'
