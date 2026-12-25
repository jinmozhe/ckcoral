import type {
  AdminDirectOrderPage,
  BatchSealIn,
  BatchSealOut,
  CategoryPointsRatioRead,
  CategoryPointsRatioUpdateIn,
  DirectOrderActionIn,
  DirectOrderBatchActionIn,
  DirectOrderBatchItemResult,
  DirectOrderBatchResult,
  DirectOrderDetailRead,
  DirectOrderRead,
  DirectOrderRemarkIn,
  DirectProductDetailRead,
  DirectProductMetaUpdateIn,
  OpenSaleExecuteIn,
  OpenSaleExecuteOut,
  OpenSalePreviewRead,
  PageResultDirectProductCardRead,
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

export const directCommerceApi = {
  listProducts: (filters: { page: number; page_size?: number; category_id?: string; search?: string }) =>
    apiRequest<PageResultDirectProductCardRead>(
      `/api/v1/admin/direct/products?${buildQuery({ page_size: 20, ...filters })}`,
    ),
  updateProductMeta: (productId: string, input: DirectProductMetaUpdateIn) =>
    apiRequest<DirectProductDetailRead>(`/api/v1/admin/direct/products/${productId}/meta`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  updateCategoryPointsRatio: (categoryId: string, input: CategoryPointsRatioUpdateIn) =>
    apiRequest<CategoryPointsRatioRead>(`/api/v1/admin/direct/categories/${categoryId}/points-ratio`, {
      method: "PUT",
      body: jsonBody(input),
    }),
  sealBatch: (input: BatchSealIn) =>
    apiRequest<BatchSealOut>("/api/v1/admin/direct/products/seal-batch", {
      method: "POST",
      body: jsonBody(input),
    }),
  openSalePreview: (batchCode?: string) =>
    apiRequest<OpenSalePreviewRead>(
      `/api/v1/admin/direct/products/open-sale-preview?${buildQuery({ batch_code: batchCode })}`,
    ),
  openSale: (input: OpenSaleExecuteIn) =>
    apiRequest<OpenSaleExecuteOut>("/api/v1/admin/direct/products/open-sale", {
      method: "POST",
      body: jsonBody(input),
    }),
  listOrders: (filters: {
    page: number;
    page_size?: number;
    status?: DirectOrderRead["status"];
    keyword?: string;
    start_date?: string;
    end_date?: string;
  }) =>
    apiRequest<AdminDirectOrderPage>(
      `/api/v1/admin/direct/orders?${buildQuery({ page_size: 20, ...filters })}`,
    ),
  orderDetail: (orderId: string) => apiRequest<DirectOrderDetailRead>(`/api/v1/admin/direct/orders/${orderId}`),
  updateRemark: (orderId: string, input: DirectOrderRemarkIn) =>
    apiRequest<DirectOrderRead>(`/api/v1/admin/direct/orders/${orderId}/remark`, {
      method: "PATCH",
      body: jsonBody(input),
    }),
  completeSingle: (orderId: string, input: DirectOrderActionIn) =>
    apiRequest<DirectOrderBatchItemResult>(`/api/v1/admin/direct/orders/${orderId}/complete`, {
      method: "POST",
      body: jsonBody(input),
    }),
  completeBatch: (input: DirectOrderBatchActionIn) =>
    apiRequest<DirectOrderBatchResult>("/api/v1/admin/direct/orders/complete/batch", {
      method: "POST",
      body: jsonBody(input),
    }),
  cancelSingle: (orderId: string, input: DirectOrderActionIn) =>
    apiRequest<DirectOrderBatchItemResult>(`/api/v1/admin/direct/orders/${orderId}/cancel`, {
      method: "POST",
      body: jsonBody(input),
    }),
  cancelBatch: (input: DirectOrderBatchActionIn) =>
    apiRequest<DirectOrderBatchResult>("/api/v1/admin/direct/orders/cancel/batch", {
      method: "POST",
      body: jsonBody(input),
    }),
};
