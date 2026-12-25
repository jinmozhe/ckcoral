import type { ConsumerUserRead, ConsumerProfileUpdate, ConsumerLoginSessionsRead, ConsumerSessionRevocationRead, RefreshSessionOut, SmsChallengeRead, SmsLoginIn, WebCapabilitiesRead, WebSessionRead } from "@ckcoral/api-client";

import { webRequest } from "@/lib/api/http";

export const webAuthApi = {
  capabilities: () => webRequest<WebCapabilitiesRead>("/api/v1/auth/web/capabilities", {}, false),
  sendSms: (phone: string) => webRequest<SmsChallengeRead>("/api/v1/auth/web/sms", { method: "POST", body: JSON.stringify({ phone }) }, false),
  login: (input: SmsLoginIn) => webRequest<WebSessionRead>("/api/v1/auth/web/login", { method: "POST", body: JSON.stringify(input) }, false),
  refresh: () => webRequest<RefreshSessionOut>("/api/v1/auth/web/refresh", { method: "POST" }, false),
  me: (signal?: globalThis.AbortSignal) => webRequest<ConsumerUserRead>("/api/v1/users/me", {}, true, signal),
  update: (input: ConsumerProfileUpdate) => webRequest<ConsumerUserRead>("/api/v1/users/me", { method: "PATCH", body: JSON.stringify(input) }),
  updateAvatar: (assetId: string | null) => webRequest<ConsumerUserRead>("/api/v1/users/me/avatar", { method: "PUT", body: JSON.stringify({ asset_id: assetId }) }),
  sessions: (signal?: globalThis.AbortSignal, page = 1) => webRequest<ConsumerLoginSessionsRead>(`/api/v1/users/me/sessions?page=${page}&page_size=20`, {}, true, signal),
  revokeSessions: (ids: string[]) => webRequest<ConsumerSessionRevocationRead>("/api/v1/users/me/sessions/revoke", { method: "POST", body: JSON.stringify({ session_ids: ids }) }),
  revocationStatus: (ids: string[]) => webRequest<ConsumerSessionRevocationRead>("/api/v1/users/me/sessions/revocation-status", { method: "POST", body: JSON.stringify({ session_ids: ids }) }),
  logout: () => webRequest<null>("/api/v1/auth/web/logout", { method: "POST" }, false),
};
