import type {
  CategoryRead,
  DirectOrderCreateIn,
  DirectOrderDetailRead,
  DirectOrderRead,
  DirectProductDetailRead,
  PageResultDirectOrderRead,
  PageResultDirectProductCardRead,
} from "@ckcoral/api-client";

import { webRequest } from "@/lib/api/http";

export const directApi = {
  listCategories: () => webRequest<CategoryRead[]>("/api/v1/product-categories", {}, false),
  listProducts: (params: { page?: number; page_size?: number; category_id?: string; search?: string }) => {
    const query = new globalThis.URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    if (params.category_id) query.set("category_id", params.category_id);
    if (params.search) query.set("search", params.search);
    return webRequest<PageResultDirectProductCardRead>(`/api/v1/direct/products?${query.toString()}`, {}, false);
  },
  productDetail: (productId: string) =>
    webRequest<DirectProductDetailRead>(`/api/v1/direct/products/${productId}`, {}, false),
  createOrder: (input: DirectOrderCreateIn) =>
    webRequest<DirectOrderRead>("/api/v1/direct/orders", { method: "POST", body: JSON.stringify(input) }),
  myOrders: (params: { page?: number; page_size?: number; status?: DirectOrderRead["status"] }) => {
    const query = new globalThis.URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    if (params.status) query.set("status", params.status);
    return webRequest<PageResultDirectOrderRead>(`/api/v1/direct/orders/me?${query.toString()}`);
  },
  myOrderDetail: (orderId: string) => webRequest<DirectOrderDetailRead>(`/api/v1/direct/orders/me/${orderId}`),
};
