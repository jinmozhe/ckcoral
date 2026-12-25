import type {
  ActiveStatusBatch,
  BatchCompleted,
  ContentPageCreate,
  ContentPageListItem,
  ContentPageRead,
  ContentPageUpdate,
  PageResultContentPageListItem,
  VersionedBatch,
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

export type ContentPageFilters = {
  page: number;
  page_size?: number;
  category_code?: ContentPageListItem["category_code"];
  is_active?: boolean;
  search?: string;
};

export const contentPagesApi = {
  list: (filters: ContentPageFilters) =>
    apiRequest<PageResultContentPageListItem>(
      `/api/v1/admin/pages?${buildQuery({ page_size: 20, ...filters })}`,
    ),
  detail: (id: string) => apiRequest<ContentPageRead>(`/api/v1/admin/pages/${id}`),
  create: (input: ContentPageCreate) =>
    apiRequest<ContentPageRead>("/api/v1/admin/pages", {
      method: "POST",
      body: jsonBody(input),
    }),
  update: (id: string, input: ContentPageUpdate) =>
    apiRequest<ContentPageRead>(`/api/v1/admin/pages/${id}`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  statusBatch: (input: ActiveStatusBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/pages/status/batch", {
      method: "PATCH",
      body: jsonBody(input),
    }),
  deleteBatch: (input: VersionedBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/pages/delete/batch", {
      method: "POST",
      body: jsonBody(input),
    }),
  remove: (id: string) =>
    apiRequest<null>(`/api/v1/admin/pages/${id}`, {
      method: "DELETE",
    }),
};
