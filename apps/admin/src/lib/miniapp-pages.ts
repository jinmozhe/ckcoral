/** 共享的小程序已注册常用页面快捷路径预设，供广告管理与内容碎片管理共用。 */
export const MINIAPP_PAGE_PRESETS: Array<{ label: string; value: string }> = [
  { label: "首页 (/pages/home/index)", value: "/pages/home/index" },
  { label: "商品分类 (/pages/category/index)", value: "/pages/category/index" },
  { label: "购物车 (/pages/cart/index)", value: "/pages/cart/index" },
  { label: "我的 (/pages/account/index)", value: "/pages/account/index" },
  { label: "积分中心 (/subpackages/finance/points/index)", value: "/subpackages/finance/points/index" },
  { label: "会员中心 (/subpackages/finance/membership/index)", value: "/subpackages/finance/membership/index" },
  { label: "推荐分享 (/subpackages/finance/referral/index)", value: "/subpackages/finance/referral/index" },
  { label: "我的钱包 (/subpackages/finance/wallets/index)", value: "/subpackages/finance/wallets/index" },
  { label: "我的订单 (/subpackages/trade/orders/index)", value: "/subpackages/trade/orders/index" },
  { label: "帮助中心 (/subpackages/service/help/index)", value: "/subpackages/service/help/index" },
];
