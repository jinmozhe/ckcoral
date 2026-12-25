"use client";

import { useEffect, useState } from "react";
import type { CheckoutRequest, PaymentAttemptCreate, RefundRequestCreate } from "@ckcoral/api-client";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const record = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const id = (value: unknown): value is string => typeof value === "string" && uuid.test(value);

export function isCheckoutIntent(value: unknown): value is CheckoutRequest {
  return record(value) && id(value.request_id) && (value.address_id == null || id(value.address_id))
    && typeof value.quote_fingerprint === "string" && Array.isArray(value.items) && value.items.length > 0 && value.items.length <= 100
    && value.items.every((item: unknown) => record(item) && id(item.sku_id) && typeof item.quantity === "number" && Number.isInteger(item.quantity) && item.quantity > 0);
}
export function isPaymentIntent(value: unknown): value is PaymentAttemptCreate {
  return record(value) && id(value.request_id) && value.channel === "wechat" && ["native", "h5"].includes(String(value.trade_type));
}
export function isRefundIntent(value: unknown): value is RefundRequestCreate {
  return record(value) && id(value.request_id) && typeof value.reason === "string" && value.reason.length > 0 && value.reason.length <= 300;
}

// Only transaction request context is stored. Cookies and authentication secrets never enter this store.
export function useOperationIntent<T>(key: string | undefined, validate: (value: unknown) => value is T) {
  const [state, setState] = useState<{ key?: string; value?: T; error?: string }>({});
  useEffect(() => {
    if (!key) return;
    try {
      const raw = globalThis.sessionStorage.getItem(key);
      const value: unknown = raw === null ? undefined : JSON.parse(raw);
      if (value !== undefined && !validate(value)) throw new Error("原交易请求记录无法读取，请保留当前页面并联系平台核对，避免重复提交。");
      setState({ key, value });
    } catch (caught) {
      setState({ key, error: caught instanceof Error ? caught.message : "无法读取原交易请求" });
    }
  }, [key, validate]);
  const ready = !!key && state.key === key && !state.error;
  function save(value: T) {
    if (!key || !ready || !validate(value)) throw new Error("交易恢复记录尚未就绪，未发送请求。");
    globalThis.sessionStorage.setItem(key, JSON.stringify(value));
    setState({ key, value });
  }
  function clear() {
    if (!key || !ready) throw new Error("无法清理交易恢复记录");
    globalThis.sessionStorage.removeItem(key);
    setState({ key });
  }
  return { ready, error: state.key === key ? state.error : undefined, value: state.key === key ? state.value : undefined, save, clear };
}
