import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { isPaymentIntent, useOperationIntent } from "./operation-intent";

const request = { request_id: "01900000-0000-7000-8000-000000000001", channel: "wechat" as const, trade_type: "native" as const };
afterEach(() => { globalThis.sessionStorage.clear(); vi.restoreAllMocks(); });

describe("交易原请求恢复", () => {
  it("刷新后保留原请求，并在切换账户时立即隔离", async () => {
    const first = renderHook(() => useOperationIntent("user-a:order-a", isPaymentIntent));
    await waitFor(() => expect(first.result.current.ready).toBe(true));
    act(() => first.result.current.save(request));
    first.unmount();
    const restored = renderHook(({ account }) => useOperationIntent(account, isPaymentIntent), { initialProps: { account: "user-a:order-a" } });
    await waitFor(() => expect(restored.result.current.value).toEqual(request));
    restored.rerender({ account: "user-b:order-a" });
    await waitFor(() => expect(restored.result.current.ready).toBe(true));
    expect(restored.result.current.value).toBeUndefined();
    expect(JSON.parse(globalThis.sessionStorage.getItem("user-a:order-a") ?? "null")).toEqual(request);
  });

  it("损坏记录禁止新交易，避免遗失原请求后重复支付", async () => {
    globalThis.sessionStorage.setItem("broken", '{"request_id":"invalid"}');
    const hook = renderHook(() => useOperationIntent("broken", isPaymentIntent));
    await waitFor(() => expect(hook.result.current.error).toBeTruthy());
    expect(hook.result.current.ready).toBe(false);
    expect(() => hook.result.current.save(request)).toThrow();
  });

  it("存储失败不更新待发送请求", async () => {
    const hook = renderHook(() => useOperationIntent("quota", isPaymentIntent));
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    vi.spyOn(globalThis.Storage.prototype, "setItem").mockImplementation(() => { throw new Error("quota exceeded"); });
    expect(() => hook.result.current.save(request)).toThrow("quota exceeded");
    expect(hook.result.current.value).toBeUndefined();
  });
});
