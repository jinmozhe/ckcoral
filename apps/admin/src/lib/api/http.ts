type ApiEnvelope<T> = {
  code: string;
  message: string;
  data: T;
  request_id: string;
};

type ApiErrorBody = {
  code?: string;
  message?: string;
  request_id?: string;
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly requestId?: string,
    public readonly retryAfter?: string,
    public readonly source: "request" | "refresh" = "request",
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const API_BASE = (process.env.VITE_API_URL || window.location.origin).replace(/\/$/, "");
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const AUTH_RETRY_EXCLUDED = new Set([
  "/api/v1/admin/auth/login",
  "/api/v1/admin/auth/refresh",
  "/api/v1/admin/auth/logout",
]);
const SESSION_ERROR_CODES = new Set([
  "AUTH_REQUIRED", "AUTH_TOKEN_INVALID", "AUTH_SESSION_REVOKED",
  "AUTH_SESSION_EXPIRED", "AUTH_REFRESH_REUSE_DETECTED",
]);

export function isSessionError(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 401 && SESSION_ERROR_CODES.has(error.code);
}

let refreshPromise: Promise<void> | null = null;
let sessionExpiredHandler: (() => void) | undefined;

export function setSessionExpiredHandler(handler: (() => void) | undefined): void {
  sessionExpiredHandler = handler;
}

function reportSessionExpired(error: unknown): void {
  if (isSessionError(error)) sessionExpiredHandler?.();
}

function readCookie(name: string): string | undefined {
  const prefix = `${encodeURIComponent(name)}=`;
  const item = document.cookie.split("; ").find((value) => value.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : undefined;
}

async function parseError(response: Response, source: ApiError["source"] = "request"): Promise<ApiError> {
  let body: ApiErrorBody = {};
  try {
    const parsed: unknown = await response.json();
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const candidate = parsed as Record<string, unknown>;
      body = {
        code: typeof candidate.code === "string" ? candidate.code : undefined,
        message: typeof candidate.message === "string" ? candidate.message : undefined,
        request_id: typeof candidate.request_id === "string" ? candidate.request_id : undefined,
      };
    }
  } catch {
    body = {};
  }
  return new ApiError(
    response.status,
    body.code ?? "REQUEST_FAILED",
    body.message ?? "请求未完成，请稍后重试",
    body.request_id,
    response.headers.get("retry-after") ?? undefined,
    source,
  );
}

async function refreshSession(): Promise<void> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const csrf = readCookie("ckcoral_admin_csrf");
      const response = await fetch(`${API_BASE}/api/v1/admin/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: csrf ? { "X-CSRF-Token": csrf } : undefined,
      });
      if (!response.ok) throw await parseError(response, "refresh");
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  options: { retryAuth?: boolean } = {},
): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  const isFormData = typeof globalThis.FormData !== "undefined" && init.body instanceof globalThis.FormData;
  if (init.body && !isFormData && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (!SAFE_METHODS.has(method)) {
    const csrf = readCookie("ckcoral_admin_csrf");
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, method, headers, credentials: "include" });
  if (!response.ok) {
    const error = await parseError(response);
    if (isSessionError(error) && options.retryAuth !== false && !AUTH_RETRY_EXCLUDED.has(path)) {
      // 首次访问或 Cookie 已清理时无法刷新，保留服务端的未登录结果。
      if (!readCookie("ckcoral_admin_csrf")) {
        reportSessionExpired(error);
        throw error;
      }
      try {
        await refreshSession();
      } catch (refreshError) {
        reportSessionExpired(refreshError);
        throw refreshError;
      }
      return apiRequest<T>(path, init, { ...options, retryAuth: false });
    }
    if (path !== "/api/v1/admin/auth/login") reportSessionExpired(error);
    throw error;
  }
  const parsed: unknown = await response.json();
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed) || !("data" in parsed)) {
    throw new ApiError(response.status, "INVALID_RESPONSE", "服务返回了无效响应");
  }
  return (parsed as ApiEnvelope<T>).data;
}

export function jsonBody(value: unknown): string {
  return JSON.stringify(value);
}

export async function apiDownload(path: string, fallbackFilename: string): Promise<void> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "GET",
    credentials: "include",
  });
  if (!response.ok) {
    throw await parseError(response);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") ?? "";
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const plainMatch = /filename="([^"]+)"/i.exec(disposition);
  const filename = utf8Match?.[1]
    ? decodeURIComponent(utf8Match[1])
    : (plainMatch?.[1] ?? fallbackFilename);
  const objectUrl = window.URL.createObjectURL(blob);
  try {
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    window.URL.revokeObjectURL(objectUrl);
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "请求未完成，请稍后重试";
}
