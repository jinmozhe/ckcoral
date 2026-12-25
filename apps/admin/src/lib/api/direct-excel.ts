import type {
  DirectOrderMarkReadOut,
  DirectOrderNoticeCountRead,
  DirectOrderRead,
  DirectSalesDashboardRead,
  ExcelBatchCommitOut,
  GoodsExcelPreviewRead,
  OrderExcelPreviewRead,
  PageResultExcelBatchHistoryRead,
} from "@ckcoral/api-client";

import { apiDownload, apiRequest } from "./http";

function buildQuery(values: Record<string, string | number | boolean | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  return query.toString();
}

export const directExcelApi = {
  previewGoods: (file: globalThis.File, batchCode?: string) => {
    const formData = new globalThis.FormData();
    formData.append("file", file);
    if (batchCode && batchCode.trim()) {
      formData.append("batch_code", batchCode.trim());
    }
    return apiRequest<GoodsExcelPreviewRead>("/api/v1/admin/direct/excel/goods/preview", {
      method: "POST",
      body: formData,
    });
  },
  commitGoods: (batchId: string) =>
    apiRequest<ExcelBatchCommitOut>(`/api/v1/admin/direct/excel/goods/${batchId}/commit`, {
      method: "POST",
    }),
  exportOrdersXlsx: (filters: {
    status?: DirectOrderRead["status"];
    keyword?: string;
    start_date?: string;
    end_date?: string;
  }) =>
    apiDownload(
      `/api/v1/admin/direct/excel/orders/export?${buildQuery(filters)}`,
      "ckcoral_direct_orders.xlsx",
    ),
  previewOrders: (file: globalThis.File) => {
    const formData = new globalThis.FormData();
    formData.append("file", file);
    return apiRequest<OrderExcelPreviewRead>("/api/v1/admin/direct/excel/orders/preview", {
      method: "POST",
      body: formData,
    });
  },
  commitOrders: (batchId: string) =>
    apiRequest<ExcelBatchCommitOut>(`/api/v1/admin/direct/excel/orders/${batchId}/commit`, {
      method: "POST",
    }),
  listBatches: (params: { kind?: "goods_import" | "orders_import"; page?: number; page_size?: number }) =>
    apiRequest<PageResultExcelBatchHistoryRead>(
      `/api/v1/admin/direct/excel/batches?${buildQuery({ page: 1, page_size: 20, ...params })}`,
    ),
  newOrderNotice: () => apiRequest<DirectOrderNoticeCountRead>("/api/v1/admin/direct/orders/new-count"),
  markOrdersRead: () =>
    apiRequest<DirectOrderMarkReadOut>("/api/v1/admin/direct/orders/mark-read", {
      method: "POST",
    }),
  salesDashboard: (params: { granularity?: "day" | "week"; days?: number }) =>
    apiRequest<DirectSalesDashboardRead>(
      `/api/v1/admin/direct/dashboard/sales?${buildQuery({ granularity: "day", days: 30, ...params })}`,
    ),
};
