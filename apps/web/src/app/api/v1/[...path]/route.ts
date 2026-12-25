import { NextResponse } from "next/server";
import { isIP } from "node:net";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const FORWARDED_HEADERS = ["accept", "content-type", "cookie", "origin", "user-agent", "x-csrf-token", "x-request-id"];
const SAFE_METHODS = new Set(["GET", "HEAD"]);
const WEB_COOKIE_NAMES = new Set(["ckcoral_web_access", "ckcoral_web_refresh", "ckcoral_web_csrf"]);
const SESSION_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function isAllowedRoute(method: string, path: string[]): boolean {
  const route = path.join("/");
  if (path.some((part) => !/^[a-zA-Z0-9_-]+$/.test(part))) return false;
  if (method === "GET" && /^(ads\/categories\/[a-z][a-z0-9_-]{1,63}|blocks\/[a-z][a-z0-9_-]{1,63}|pages(\/[a-z][a-z0-9_-]{1,63})?)$/.test(route)) return true;
  if (method === "GET" && route === "payments/intent") return true;
  if (method === "GET" && /^(system\/help|distribution\/me\/(profile|wallets|commissions|withdrawals|referrer)|distribution\/me\/wallets\/(commission|consumption)\/ledgers|users\/me\/points(\/ledgers)?)$/.test(route)) return true;
  if (method === "POST" && route === "distribution/me/referrer") return true;
  if (method === "POST" && path.length === 3 && path[0] === "order-items" && SESSION_ID.test(path[1] ?? "") && path[2] === "review") return true;
  if (method === "GET" && path.length === 5 && path[0] === "orders" && SESSION_ID.test(path[1] ?? "") && path[2] === "payment-attempts" && path[3] === "by-request" && SESSION_ID.test(path[4] ?? "")) return true;
  if (method === "GET" && /^(system\/(site-profile|support)|auth\/web\/capabilities|product-categories|products(\/recommended)?|direct\/products|direct\/orders\/me|direct\/me\/(summary|points\/ledgers)|feedbacks(\/eligibility)?|addresses|cart-items|checkout\/intent|refunds(\/intent)?|orders|users\/me\/(sessions|closure-precheck))$/.test(route)) return true;
  if (method === "GET" && path.length === 3 && path[0] === "direct" && path[1] === "products" && SESSION_ID.test(path[2] ?? "")) return true;
  if (method === "GET" && path.length === 4 && path[0] === "direct" && path[1] === "orders" && path[2] === "me" && SESSION_ID.test(path[3] ?? "")) return true;
  if (method === "POST" && /^(direct\/orders|feedbacks(\/images)?)$/.test(route)) return true;
  if (method === "POST" && /^auth\/web\/(sms|login|register|password-login|password-reset|password-change|refresh|logout)$/.test(route)) return true;
  if (method === "POST" && /^(users\/me\/(avatar-assets|sessions\/(revoke|revocation-status))|addresses|cart-items|orders|checkout\/preview)$/.test(route)) return true;
  if (["GET", "PATCH"].includes(method) && route === "users/me") return true;
  if (method === "PUT" && route === "users/me/avatar") return true;
  if (path.length === 2 && SESSION_ID.test(path[1] ?? "")) {
    if (path[0] === "products") return method === "GET";
    if (path[0] === "addresses") return ["PUT", "DELETE"].includes(method);
    if (path[0] === "orders") return method === "GET";
    if (path[0] === "refunds") return method === "GET";
    if (path[0] === "cart-items") return ["PATCH", "DELETE"].includes(method);
  }
  if (method === "GET" && path.length === 3 && ["orders", "refunds"].includes(path[0] ?? "") && path[1] === "by-request" && SESSION_ID.test(path[2] ?? "")) return true;
  if (method === "POST" && path.length === 4 && path[0] === "orders" && SESSION_ID.test(path[1] ?? "") && path[2] === "fulfillment" && path[3] === "confirm-receipt") return true;
  if (path.length === 3 && path[0] === "orders" && SESSION_ID.test(path[1] ?? "")) {
    if (method === "POST") return ["cancel", "refunds", "payment-attempts"].includes(path[2] ?? "");
    if (method === "GET") return ["payment-status", "fulfillment"].includes(path[2] ?? "");
  }
  return false;
}

function webCookies(cookieHeader: string): string {
  return cookieHeader
    .split(";")
    .map((item) => item.trim())
    .filter((item) => WEB_COOKIE_NAMES.has(item.split("=", 1)[0] ?? ""))
    .join("; ");
}

function configuredWebOrigin(): string | undefined {
  const value = process.env.WEB_PUBLIC_ORIGIN;
  if (!value) return undefined;
  try {
    const url = new URL(value);
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
      return undefined;
    }
    return url.origin;
  } catch {
    return undefined;
  }
}

async function proxy(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const backendURL = process.env.BACKEND_INTERNAL_URL;
  if (!backendURL) return NextResponse.json({ code: "SERVICE_UNAVAILABLE", message: "后端服务尚未配置", request_id: request.headers.get("x-request-id") ?? "" }, { status: 503 });
  const { path } = await context.params;
  const source = new URL(request.url);
  if (!isAllowedRoute(request.method, path)) {
    return NextResponse.json(
      { code: "NOT_FOUND", message: "接口不存在", request_id: request.headers.get("x-request-id") ?? "" },
      { status: 404, headers: { "Cache-Control": "no-store" } },
    );
  }
  const webOrigin = configuredWebOrigin();
  if (!SAFE_METHODS.has(request.method) && !webOrigin) {
    return NextResponse.json(
      { code: "SERVICE_UNAVAILABLE", message: "Web 公开来源尚未配置", request_id: request.headers.get("x-request-id") ?? "" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!SAFE_METHODS.has(request.method) && request.headers.get("origin") !== webOrigin) {
    return NextResponse.json(
      { code: "CSRF_REJECTED", message: "请求来源不在允许范围内", request_id: request.headers.get("x-request-id") ?? "" },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }
  const target = new URL(`/api/v1/${path.join("/")}${source.search}`, backendURL);
  const headers = new Headers();
  if (process.env.WEB_TRUST_PROXY_IP === "true") {
    const clientIp = request.headers.get("x-real-ip");
    if (clientIp && isIP(clientIp)) headers.set("x-forwarded-for", clientIp);
  }
  for (const name of FORWARDED_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, name === "cookie" ? webCookies(value) : value);
  }
  try {
    const requestInit: RequestInit & { duplex?: "half" } = {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
      cache: "no-store",
      redirect: "manual",
      signal: globalThis.AbortSignal.timeout(20000),
    };
    if (requestInit.body) requestInit.duplex = "half";
    const response = await fetch(target, requestInit);
    const outgoing = new Headers();
    outgoing.set("Cache-Control", "no-store");
    for (const name of ["cache-control", "content-type", "retry-after", "x-request-id", "x-trace-id"]) {
      const value = response.headers.get(name);
      if (value) outgoing.set(name, value);
    }
    const responseHeaders = response.headers as Headers & { getSetCookie?: () => string[] };
    for (const cookie of responseHeaders.getSetCookie?.() ?? []) {
      if (cookie.startsWith("ckcoral_web_")) outgoing.append("set-cookie", cookie);
    }
    return new NextResponse(response.body, { status: response.status, headers: outgoing });
  } catch {
    return NextResponse.json({ code: "SERVICE_UNAVAILABLE", message: "后端服务不可用", request_id: request.headers.get("x-request-id") ?? "" }, { status: 503 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
