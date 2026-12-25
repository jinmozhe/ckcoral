const pages: Record<string, string> = {
  "/pages/home/index": "/", "/pages/category/index": "/products",
  "/pages/cart/index": "/cart", "/pages/account/index": "/account",
  "/subpackages/account/auth/index": "/login", "/subpackages/account/profile/index": "/account",
  "/subpackages/account/settings/index": "/account", "/subpackages/account/sessions/index": "/account",
  "/subpackages/trade/orders/index": "/orders",
  "/subpackages/account/addresses/index": "/addresses", "/subpackages/account/closure/index": "/help",
  "/subpackages/service/help/index": "/help",
  "/subpackages/finance/membership/index": "/benefits", "/subpackages/finance/wallets/index": "/benefits",
  "/subpackages/finance/ledgers/index": "/benefits", "/subpackages/finance/commissions/index": "/benefits",
  "/subpackages/finance/withdrawals/index": "/benefits", "/subpackages/finance/referral/index": "/benefits",
  "/subpackages/finance/points/index": "/benefits",
};

export function contentHref(value: string): string | undefined {
  const parsed = new globalThis.URL(value, "https://store.invalid");
  if (!value.startsWith("/")) return parsed.protocol === "https:" && !parsed.username && !parsed.password ? parsed.href : undefined;
  const id = parsed.searchParams.get("id");
  if (id && /^[0-9a-f-]{36}$/i.test(id)) {
    if (parsed.pathname === "/subpackages/catalog/detail/index") return `/products/${id}`;
    if (parsed.pathname === "/subpackages/trade/order-detail/index") return `/orders/${id}`;
  }
  if (parsed.pathname === "/pages/category/index") {
    const category = parsed.searchParams.get("category_id");
    return category ? `/products?category_id=${encodeURIComponent(category)}` : "/products";
  }
  return pages[parsed.pathname];
}
