import type {
  ActiveStatusBatch,
  BatchCompleted,
  ContentBlockCreate,
  ContentBlockListItem,
  ContentBlockRead,
  ContentBlockUpdate,
  PageResultContentBlockListItem,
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

export type ContentBlockFilters = {
  page: number;
  page_size?: number;
  delivery_status?: ContentBlockListItem["delivery_status"];
  search?: string;
};

export const contentBlocksApi = {
  list: (filters: ContentBlockFilters) =>
    apiRequest<PageResultContentBlockListItem>(
      `/api/v1/admin/blocks?${buildQuery({ page_size: 20, ...filters })}`,
    ),
  detail: (id: string) => apiRequest<ContentBlockRead>(`/api/v1/admin/blocks/${id}`),
  create: (input: ContentBlockCreate) =>
    apiRequest<ContentBlockRead>("/api/v1/admin/blocks", {
      method: "POST",
      body: jsonBody(input),
    }),
  update: (id: string, input: ContentBlockUpdate) =>
    apiRequest<ContentBlockRead>(`/api/v1/admin/blocks/${id}`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  statusBatch: (input: ActiveStatusBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/blocks/status/batch", {
      method: "PATCH",
      body: jsonBody(input),
    }),
  deleteBatch: (input: VersionedBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/blocks/delete/batch", {
      method: "POST",
      body: jsonBody(input),
    }),
  remove: (id: string) =>
    apiRequest<null>(`/api/v1/admin/blocks/${id}`, {
      method: "DELETE",
    }),
};
