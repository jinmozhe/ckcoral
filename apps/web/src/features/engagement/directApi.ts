import type {
  MemberDirectSummaryRead,
  PageResultMemberPointsLedgerRead,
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
};
