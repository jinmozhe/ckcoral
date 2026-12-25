import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "@/test/setup";
import { AuthForm } from "./auth/AuthForm";
import { webAuthApi } from "./auth/api";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh: vi.fn() }) }));
function view(node: ReactNode) {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{node}</QueryClientProvider>);
}
afterEach(() => vi.restoreAllMocks());

describe("consumer SMS login", () => {
  it("keeps authentication closed when capabilities are unavailable", async () => {
    vi.spyOn(webAuthApi, "capabilities").mockRejectedValue(new Error("无法确认登录服务"));
    view(<AuthForm />);
    await screen.findByRole("alert");
    expect(screen.queryByRole("button", { name: "获取验证码" })).not.toBeInTheDocument();
  });

  it("invalidates the challenge when the user changes the phone number", async () => {
    vi.spyOn(webAuthApi, "capabilities").mockResolvedValue({ login_enabled: true, registration_enabled: true });
    const send = vi.spyOn(webAuthApi, "sendSms").mockResolvedValue({ challenge_id: "01900000-0000-7000-8000-000000000001", expires_in: 300, retry_after: 60 });
    view(<AuthForm />);
    const phone = await screen.findByLabelText("手机号");
    fireEvent.change(phone, { target: { value: "13800138000" } });
    fireEvent.click(screen.getByRole("button", { name: "获取验证码" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("+8613800138000"));
    await screen.findByText("验证码已发送，5 分钟内有效。");
    fireEvent.change(phone, { target: { value: "13900139000" } });
    expect(screen.getByRole("button", { name: "验证并登录" })).toBeDisabled();
  });

  it("sends the challenge to the Web endpoint without a password or client token", async () => {
    let received: unknown;
    server.use(http.post("http://localhost:3000/api/v1/auth/web/login", async ({ request }) => {
      received = await request.json();
      return HttpResponse.json({ data: { user: { id: "user", display_name: null, avatar: null, phone_bound: true, phone_masked: "***00" }, session_id: "session" } });
    }));
    const input = { phone: "+8613800138000", code: "123456", challenge_id: "01900000-0000-7000-8000-000000000001" };
    await webAuthApi.login(input);
    expect(received).toEqual(input);
    expect(globalThis.localStorage.length).toBe(0);
  });
});
