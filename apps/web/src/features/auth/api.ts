import type {
  ConsumerLoginSessionsRead,
  ConsumerProfileUpdate,
  ConsumerSessionRevocationRead,
  ConsumerUserRead,
  PasswordChangeIn,
  PublicContentPageRead,
  RefreshSessionOut,
  SmsChallengeRead,
  SmsLoginIn,
  SmsSendIn,
  WebCapabilitiesRead,
  WebPasswordLoginIn,
  WebPasswordResetIn,
  WebRegisterIn,
  WebSessionRead,
} from "@ckcoral/api-client";

import { webRequest } from "@/lib/api/http";

export const webAuthApi = {
  capabilities: () => webRequest<WebCapabilitiesRead>("/api/v1/auth/web/capabilities", {}, false),
  sendSms: (phone: string, purpose: SmsSendIn["purpose"] = "login") =>
    webRequest<SmsChallengeRead>(
      "/api/v1/auth/web/sms",
      { method: "POST", body: JSON.stringify({ phone, purpose }) },
      false,
    ),
  login: (input: SmsLoginIn) =>
    webRequest<WebSessionRead>("/api/v1/auth/web/login", { method: "POST", body: JSON.stringify(input) }, false),
  passwordLogin: (input: WebPasswordLoginIn) =>
    webRequest<WebSessionRead>(
      "/api/v1/auth/web/password-login",
      { method: "POST", body: JSON.stringify(input) },
      false,
    ),
  register: (input: WebRegisterIn) =>
    webRequest<WebSessionRead>("/api/v1/auth/web/register", { method: "POST", body: JSON.stringify(input) }, false),
  passwordReset: (input: WebPasswordResetIn) =>
    webRequest<null>("/api/v1/auth/web/password-reset", { method: "POST", body: JSON.stringify(input) }, false),
  changePassword: (input: PasswordChangeIn) =>
    webRequest<RefreshSessionOut>("/api/v1/auth/web/password-change", { method: "POST", body: JSON.stringify(input) }),
  refresh: () => webRequest<RefreshSessionOut>("/api/v1/auth/web/refresh", { method: "POST" }, false),
  publicPage: (slug: string) => webRequest<PublicContentPageRead>(`/api/v1/pages/${encodeURIComponent(slug)}`, {}, false),
  me: (signal?: globalThis.AbortSignal) => webRequest<ConsumerUserRead>("/api/v1/users/me", {}, true, signal),
  update: (input: ConsumerProfileUpdate) =>
    webRequest<ConsumerUserRead>("/api/v1/users/me", { method: "PATCH", body: JSON.stringify(input) }),
  updateAvatar: (assetId: string | null) =>
    webRequest<ConsumerUserRead>("/api/v1/users/me/avatar", { method: "PUT", body: JSON.stringify({ asset_id: assetId }) }),
  sessions: (signal?: globalThis.AbortSignal, page = 1) =>
    webRequest<ConsumerLoginSessionsRead>(`/api/v1/users/me/sessions?page=${page}&page_size=20`, {}, true, signal),
  revokeSessions: (ids: string[]) =>
    webRequest<ConsumerSessionRevocationRead>("/api/v1/users/me/sessions/revoke", {
      method: "POST",
      body: JSON.stringify({ session_ids: ids }),
    }),
  revocationStatus: (ids: string[]) =>
    webRequest<ConsumerSessionRevocationRead>("/api/v1/users/me/sessions/revocation-status", {
      method: "POST",
      body: JSON.stringify({ session_ids: ids }),
    }),
  logout: () => webRequest<null>("/api/v1/auth/web/logout", { method: "POST" }, false),
};
