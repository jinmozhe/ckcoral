"""小程序已注册页面路径白名单与公共校验。"""

from __future__ import annotations

from urllib.parse import urlsplit

# 允许配置站内跳转的小程序已注册页面白名单。
ALLOWED_MINIAPP_PATHS: frozenset[str] = frozenset(
    {
        "/pages/home/index",
        "/pages/category/index",
        "/pages/cart/index",
        "/pages/account/index",
        "/subpackages/catalog/detail/index",
        "/subpackages/account/auth/index",
        "/subpackages/account/privacy/index",
        "/subpackages/account/profile/index",
        "/subpackages/account/settings/index",
        "/subpackages/account/sessions/index",
        "/subpackages/account/closure/index",
        "/subpackages/finance/membership/index",
        "/subpackages/finance/wallets/index",
        "/subpackages/finance/ledgers/index",
        "/subpackages/finance/commissions/index",
        "/subpackages/finance/withdrawals/index",
        "/subpackages/finance/referral/index",
        "/subpackages/finance/points/index",
        "/subpackages/trade/checkout/index",
        "/subpackages/trade/orders/index",
        "/subpackages/trade/order-detail/index",
        "/subpackages/service/refund-apply/index",
        "/subpackages/service/refunds/index",
        "/subpackages/service/refund-detail/index",
        "/subpackages/service/review/index",
        "/subpackages/service/help/index",
    }
)


def validate_miniapp_path(value: str) -> str:
    """校验以 / 开头的小程序站内已注册页面路径。"""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("小程序页面路径不能为空")
    if len(cleaned) > 500:
        raise ValueError("小程序页面路径长度不能超过 500 个字符")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("小程序页面路径不能包含空白或控制字符")
    if ".." in cleaned or "\\" in cleaned:
        raise ValueError("小程序页面路径包含非法字符")
    parsed = urlsplit(cleaned)
    if parsed.scheme or parsed.netloc or parsed.fragment:
        raise ValueError("仅支持以 / 开头的小程序站内页面路径，不支持外部链接或锚点")
    if parsed.path not in ALLOWED_MINIAPP_PATHS:
        raise ValueError("小程序页面路径不在允许的已注册页面范围内")
    return cleaned


def validate_https_url(value: str) -> str:
    """校验规范的外部 HTTPS 链接。"""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("链接地址不能为空")
    if len(cleaned) > 500:
        raise ValueError("链接地址长度不能超过 500 个字符")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("链接地址不能包含空白或控制字符")
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password or "\\" in cleaned:
        raise ValueError("外部链接仅支持规范的 https:// 地址")
    return cleaned


__all__ = ["ALLOWED_MINIAPP_PATHS", "validate_https_url", "validate_miniapp_path"]
