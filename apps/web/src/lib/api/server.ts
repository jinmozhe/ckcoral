import {
  getSiteProfileApiV1SystemSiteProfileGet,
  getSystemStatusApiV1SystemStatusGet,
} from "@ckcoral/api-client";
import type {
  ConsumerUserRead,
  PublicContentPageRead,
  SiteProfileRead,
  SystemStatus,
  WebCapabilitiesRead,
} from "@ckcoral/api-client";
import { createClient } from "@ckcoral/api-client/client";
import { cookies } from "next/headers";
import { cache } from "react";

const WEB_COOKIE_NAMES = new Set(["ckcoral_web_access", "ckcoral_web_refresh", "ckcoral_web_csrf"]);

export const fetchSiteProfile = cache(async (): Promise<SiteProfileRead> => {
  const baseURL = process.env.BACKEND_INTERNAL_URL;
  if (!baseURL) throw new Error("商城服务尚未配置");
  const serverClient = createClient({ baseURL });
  const result = await getSiteProfileApiV1SystemSiteProfileGet({
    client: serverClient,
    throwOnError: true,
    signal: globalThis.AbortSignal.timeout(10000),
  });
  return result.data.data;
});

function webCookies(cookieHeader: string): string {
  return cookieHeader
    .split(";")
    .map((item) => item.trim())
    .filter((item) => WEB_COOKIE_NAMES.has(item.split("=", 1)[0] ?? ""))
    .join("; ");
}

export async function fetchInitialSystemStatus(): Promise<SystemStatus> {
  const baseURL = process.env.BACKEND_INTERNAL_URL;
  if (!baseURL) {
    return { status: "unavailable" };
  }
  const serverClient = createClient({ baseURL });
  try {
    const result = await getSystemStatusApiV1SystemStatusGet({ client: serverClient, throwOnError: true });
    return result.data.data;
  } catch {
    return { status: "unavailable" };
  }
}

export type RegistrationState = "enabled" | "disabled" | "unavailable";

export async function fetchRegistrationState(): Promise<RegistrationState> {
  const baseURL = process.env.BACKEND_INTERNAL_URL;
  if (!baseURL) return "unavailable";

  try {
    const response = await fetch(new URL("/api/v1/auth/web/capabilities", baseURL), { cache: "no-store", signal: globalThis.AbortSignal.timeout(10000) });
    if (!response.ok) return "unavailable";
    const result = await response.json() as { data: WebCapabilitiesRead };
    return result.data.registration_enabled ? "enabled" : "disabled";
  } catch {
    return "unavailable";
  }
}

export class ServerAuthError extends Error {
  constructor(public readonly status: number) {
    super("Server authentication request failed");
  }
}

export type ServerAuthenticationState = "authenticated" | "anonymous" | "unavailable";

export async function fetchCurrentUser(): Promise<ConsumerUserRead> {
  const baseURL = process.env.BACKEND_INTERNAL_URL;
  if (!baseURL) throw new ServerAuthError(503);
  const cookieStore = await cookies();
  const response = await fetch(new URL("/api/v1/users/me", baseURL), {
    cache: "no-store",
    signal: globalThis.AbortSignal.timeout(10000),
    headers: { accept: "application/json", cookie: webCookies(cookieStore.toString()) },
  });
  if (!response.ok) throw new ServerAuthError(response.status);
  const payload = (await response.json()) as { data: ConsumerUserRead };
  return payload.data;
}

export async function fetchAuthenticationState(): Promise<ServerAuthenticationState> {
  try {
    await fetchCurrentUser();
    return "authenticated";
  } catch (error) {
    if (error instanceof ServerAuthError && error.status === 401) return "anonymous";
    return "unavailable";
  }
}

export type ContentPageFetchResult =
  | { status: "ok"; page: PublicContentPageRead }
  | { status: "not_found" }
  | { status: "unavailable" };

export async function fetchContentPage(slug: string): Promise<ContentPageFetchResult> {
  const baseURL = process.env.BACKEND_INTERNAL_URL;
  if (!baseURL) return { status: "unavailable" };
  try {
    const response = await fetch(new URL(`/api/v1/pages/${encodeURIComponent(slug)}`, baseURL), {
      cache: "no-store",
      signal: globalThis.AbortSignal.timeout(10000),
      headers: { accept: "application/json" },
    });
    if (response.status === 404) return { status: "not_found" };
    if (!response.ok) return { status: "unavailable" };
    const payload = (await response.json()) as { data: PublicContentPageRead };
    return { status: "ok", page: payload.data };
  } catch {
    return { status: "unavailable" };
  }
}
