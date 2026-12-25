import type {
  AddressInput, AddressRead, AddressUpdate, CartItemInput, CartItemRead, CartItemUpdate,
  CategoryRead, CheckoutQuote, CheckoutRequest, ConsumerCartItemRead, ConsumerTradeOrderRead,
  FulfillmentRead, OperationIntentRead, OrderRead, PageResultConsumerTradeOrderRead,
  PageResultPublicProductRead, PaymentAttemptCreate, PaymentAttemptRead, PaymentStatusRead,
  PublicProductDetailRead, PublicProductRead, PublicProductsApiV1ProductsGetData,
  RefundRequestCreate, RefundRequestRead, PageResultConsumerRefundRead, ConsumerRefundLookupRead,
} from "@ckcoral/api-client";
import { webRequest } from "./http";

const body = (value: unknown) => JSON.stringify(value);
export const shopApi = {
  categories: () => webRequest<CategoryRead[]>("/api/v1/product-categories"),
  recommended: () => webRequest<PublicProductRead[]>("/api/v1/products/recommended"),
  products: (query: NonNullable<PublicProductsApiV1ProductsGetData["query"]>) => {
    const search = new globalThis.URLSearchParams();
    for (const [key, value] of Object.entries(query)) if (value != null && value !== "") search.set(key, String(value));
    return webRequest<PageResultPublicProductRead>(`/api/v1/products?${search}`);
  },
  product: (id: string) => webRequest<PublicProductDetailRead>(`/api/v1/products/${id}`),
  cart: () => webRequest<ConsumerCartItemRead[]>("/api/v1/cart-items"),
  addCart: (input: CartItemInput) => webRequest<CartItemRead>("/api/v1/cart-items", { method: "POST", body: body(input) }),
  updateCart: (id: string, input: CartItemUpdate) => webRequest<CartItemRead>(`/api/v1/cart-items/${id}`, { method: "PATCH", body: body(input) }),
  removeCart: (id: string) => webRequest<null>(`/api/v1/cart-items/${id}`, { method: "DELETE" }),
  addresses: () => webRequest<AddressRead[]>("/api/v1/addresses"),
  addAddress: (input: AddressInput) => webRequest<AddressRead>("/api/v1/addresses", { method: "POST", body: body(input) }),
  updateAddress: (id: string, input: AddressUpdate) => webRequest<AddressRead>(`/api/v1/addresses/${id}`, { method: "PUT", body: body(input) }),
  removeAddress: (id: string, revision: number) => webRequest<null>(`/api/v1/addresses/${id}?revision=${revision}`, { method: "DELETE" }),
  checkoutIntent: () => webRequest<OperationIntentRead>("/api/v1/checkout/intent"),
  preview: (input: CheckoutRequest) => webRequest<CheckoutQuote>("/api/v1/checkout/preview", { method: "POST", body: body(input) }),
  order: (input: CheckoutRequest) => webRequest<OrderRead>("/api/v1/orders", { method: "POST", body: body(input) }),
  orderByRequest: (id: string) => webRequest<OrderRead>(`/api/v1/orders/by-request/${id}`),
  orders: (page: number) => webRequest<PageResultConsumerTradeOrderRead>(`/api/v1/orders?page=${page}&page_size=10`),
  orderDetail: (id: string) => webRequest<ConsumerTradeOrderRead>(`/api/v1/orders/${id}`),
  cancel: (id: string) => webRequest<OrderRead>(`/api/v1/orders/${id}/cancel`, { method: "POST" }),
  receipt: (id: string, revision: number) => webRequest<FulfillmentRead>(`/api/v1/orders/${id}/fulfillment/confirm-receipt`, { method: "POST", body: body({ revision }) }),
  paymentIntent: () => webRequest<OperationIntentRead>("/api/v1/payments/intent"),
  pay: (id: string, input: PaymentAttemptCreate) => webRequest<PaymentAttemptRead>(`/api/v1/orders/${id}/payment-attempts`, { method: "POST", body: body(input) }),
  paymentStatus: (id: string) => webRequest<PaymentStatusRead>(`/api/v1/orders/${id}/payment-status`),
  paymentByRequest: (id: string, requestId: string) => webRequest<PaymentStatusRead>(`/api/v1/orders/${id}/payment-attempts/by-request/${requestId}`),
  refundIntent: () => webRequest<OperationIntentRead>("/api/v1/refunds/intent"),
  refund: (id: string, input: RefundRequestCreate) => webRequest<RefundRequestRead>(`/api/v1/orders/${id}/refunds`, { method: "POST", body: body(input) }),
  refunds: (orderId: string, page: number) => webRequest<PageResultConsumerRefundRead>(`/api/v1/refunds?order_id=${orderId}&page=${page}&page_size=10`),
  refundByRequest: (id: string) => webRequest<ConsumerRefundLookupRead>(`/api/v1/refunds/by-request/${id}`),
};
