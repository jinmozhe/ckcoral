import type {
  ActiveStatusBatch,
  AdCategoryCreate,
  AdCategoryRead,
  AdCategoryUpdate,
  AdInput,
  AdRead,
  AdUpdate,
  BatchCompleted,
  PageResultAdCategoryRead,
  PageResultAdRead,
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

export type AdCategoryFilters = {
  page: number;
  page_size?: number;
  search?: string;
  is_active?: boolean;
};

export type AdFilters = {
  page: number;
  page_size?: number;
  category_id?: string;
  delivery_status?: AdRead["delivery_status"];
  link_type?: AdRead["link_type"];
  search?: string;
};

export const advertisingApi = {
  categories: (filters: AdCategoryFilters) =>
    apiRequest<PageResultAdCategoryRead>(
      `/api/v1/admin/ad-categories?${buildQuery({ page_size: 20, ...filters })}`,
    ),
  allCategories: () => apiRequest<AdCategoryRead[]>("/api/v1/admin/ad-categories/all"),
  createCategory: (input: AdCategoryCreate) =>
    apiRequest<AdCategoryRead>("/api/v1/admin/ad-categories", {
      method: "POST",
      body: jsonBody(input),
    }),
  updateCategory: (id: string, input: AdCategoryUpdate) =>
    apiRequest<AdCategoryRead>(`/api/v1/admin/ad-categories/${id}`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  categoriesStatusBatch: (input: ActiveStatusBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/ad-categories/status/batch", {
      method: "PATCH",
      body: jsonBody(input),
    }),
  deleteCategory: (id: string) =>
    apiRequest<null>(`/api/v1/admin/ad-categories/${id}`, {
      method: "DELETE",
    }),

  ads: (filters: AdFilters) =>
    apiRequest<PageResultAdRead>(`/api/v1/admin/ads?${buildQuery({ page_size: 20, ...filters })}`),
  adDetail: (id: string) => apiRequest<AdRead>(`/api/v1/admin/ads/${id}`),
  createAd: (input: AdInput) =>
    apiRequest<AdRead>("/api/v1/admin/ads", {
      method: "POST",
      body: jsonBody(input),
    }),
  updateAd: (id: string, input: AdUpdate) =>
    apiRequest<AdRead>(`/api/v1/admin/ads/${id}`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  adsStatusBatch: (input: ActiveStatusBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/ads/status/batch", {
      method: "PATCH",
      body: jsonBody(input),
    }),
  adsDeleteBatch: (input: VersionedBatch) =>
    apiRequest<BatchCompleted>("/api/v1/admin/ads/delete/batch", {
      method: "POST",
      body: jsonBody(input),
    }),
  deleteAd: (id: string) =>
    apiRequest<null>(`/api/v1/admin/ads/${id}`, {
      method: "DELETE",
    }),
};
