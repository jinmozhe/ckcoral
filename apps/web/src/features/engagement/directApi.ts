import type {
  AssetRead,
  FeedbackCreateIn,
  FeedbackEligibilityRead,
  MemberDirectSummaryRead,
  PageResultMemberPointsLedgerRead,
  PageResultPublicFeedbackRead,
  PublicFeedbackRead,
} from "@ckcoral/api-client";

import { webRequest } from "@/lib/api/http";

export const directEngagementApi = {
  summary: () => webRequest<MemberDirectSummaryRead>("/api/v1/direct/me/summary"),
  pointsLedgers: (params: { page?: number; page_size?: number }) => {
    const query = new globalThis.URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    return webRequest<PageResultMemberPointsLedgerRead>(
      `/api/v1/direct/me/points/ledgers?${query.toString()}`,
    );
  },
  listFeedbacks: (params: { page?: number; page_size?: number }) => {
    const query = new globalThis.URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    return webRequest<PageResultPublicFeedbackRead>(`/api/v1/feedbacks?${query.toString()}`, {}, false);
  },
  feedbackEligibility: () =>
    webRequest<FeedbackEligibilityRead>("/api/v1/feedbacks/eligibility", {}, false),
  uploadFeedbackImage: (file: globalThis.File) => {
    const formData = new globalThis.FormData();
    formData.append("file", file);
    return webRequest<AssetRead>("/api/v1/feedbacks/images", {
      method: "POST",
      body: formData,
    });
  },
  createFeedback: (input: FeedbackCreateIn) =>
    webRequest<PublicFeedbackRead>("/api/v1/feedbacks", {
      method: "POST",
      body: JSON.stringify(input),
    }),
};
