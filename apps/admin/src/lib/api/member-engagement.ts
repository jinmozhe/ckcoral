import type {
  ManualPointsAdjustIn,
  ManualPointsAdjustOut,
  PageResultPointsRuleRead,
  PointsRuleCreateIn,
  PointsRuleRead,
  PointsRuleUpdateIn,
} from "@ckcoral/api-client";

import { apiRequest, jsonBody } from "./http";

function buildQuery(values: Record<string, string | number | boolean | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  return query.toString();
}

export const memberEngagementApi = {
  listPointsRules: (params: { page: number; page_size?: number }) =>
    apiRequest<PageResultPointsRuleRead>(
      `/api/v1/admin/points-rules?${buildQuery({ page_size: 50, ...params })}`,
    ),
  createPointsRule: (input: PointsRuleCreateIn) =>
    apiRequest<PointsRuleRead>("/api/v1/admin/points-rules", {
      method: "POST",
      body: jsonBody(input),
    }),
  updatePointsRule: (ruleId: string, input: PointsRuleUpdateIn) =>
    apiRequest<PointsRuleRead>(`/api/v1/admin/points-rules/${ruleId}`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  manualAdjustPoints: (input: ManualPointsAdjustIn) =>
    apiRequest<ManualPointsAdjustOut>("/api/v1/admin/direct/points/manual-adjust", {
      method: "POST",
      body: jsonBody(input),
    }),
};
