"use client";

import type { FormEvent } from "react";
import type { SiteProfileRead, SmsChallengeRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { webAuthApi } from "./api";
import { errorMessage } from "@/lib/api/http";
import { SiteBrand } from "@/features/site";

export function AuthForm({ siteProfile }: { mode?: "login" | "register"; registrationEnabled?: boolean; siteProfile?: SiteProfileRead }) {
  const router = useRouter();
  const client = useQueryClient();
  const capabilities = useQuery({ queryKey: ["web-capabilities"], queryFn: webAuthApi.capabilities });
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [challenge, setChallenge] = useState<SmsChallengeRead>();
  const [challengePhone, setChallengePhone] = useState("");
  const [remaining, setRemaining] = useState(0);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const busy = useRef(false);
  useEffect(() => {
    if (!remaining) return;
    const timer = globalThis.setTimeout(() => setRemaining((value) => Math.max(0, value - 1)), 1000);
    return () => globalThis.clearTimeout(timer);
  }, [remaining]);
  async function send() {
    if (busy.current || remaining > 0) return;
    if (!/^1[3-9][0-9]{9}$/.test(phone)) { setError("请输入有效的中国大陆手机号"); return; }
    busy.current = true; setPending(true); setError(undefined); setChallenge(undefined);
    try {
      const result = await webAuthApi.sendSms(`+86${phone}`);
      if (!Number.isInteger(result.retry_after) || (result.retry_after ?? 0) <= 0) throw new Error("验证码响应无效，请稍后重试");
      setChallenge(result); setChallengePhone(phone); setRemaining(result.retry_after ?? 60); setCode("");
    } catch (caught) { setError(errorMessage(caught)); }
    finally { busy.current = false; setPending(false); }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current || !challenge || challengePhone !== phone) return;
    busy.current = true; setPending(true); setError(undefined);
    try {
      await webAuthApi.login({ phone: `+86${phone}`, challenge_id: challenge.challenge_id, code });
      client.clear();
      const next = new globalThis.URLSearchParams(window.location.search).get("next");
      const target = next && /^\/(account|cart|checkout|orders|addresses|benefits)(\/|\?|$)/.test(next) && !next.includes("\\") ? next : "/account";
      router.replace(target); router.refresh();
    } catch (caught) { setError(errorMessage(caught)); }
    finally { busy.current = false; setPending(false); }
  }
  return <main className="auth-shell">
    <section className="auth-panel" aria-labelledby="auth-title">
      <SiteBrand profile={siteProfile} />
      <div className="auth-heading"><h1 id="auth-title">手机号登录</h1><p>使用已验证的手机号访问商城账户，查看订单与收货信息。</p></div>
      {capabilities.isPending && <p role="status">正在确认登录服务</p>}
      {capabilities.error && <div role="alert">{errorMessage(capabilities.error)}<button onClick={() => void capabilities.refetch()}>重试</button></div>}
      {capabilities.data && !capabilities.data.login_enabled && <p role="status">网页短信登录尚未开放，您可以继续浏览商品。</p>}
      {error && <div className="form-alert" role="alert">{error}</div>}
      {capabilities.data?.login_enabled && <form className="auth-form" onSubmit={submit}>
        <label htmlFor="phone">手机号</label>
        <input id="phone" autoComplete="tel-national" inputMode="tel" maxLength={11} required value={phone} disabled={pending} onChange={(event) => { setPhone(event.target.value); setChallenge(undefined); }} />
        <button type="button" className="secondary-action" disabled={pending || remaining > 0} onClick={() => void send()}>{remaining ? `${remaining} 秒后重新获取` : "获取验证码"}</button>
        {challenge && <p role="status">验证码已发送，5 分钟内有效。</p>}
        <label htmlFor="sms-code">验证码</label>
        <input id="sms-code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={code} disabled={pending} onChange={(event) => setCode(event.target.value)} />
        {capabilities.data.registration_enabled && <p className="field-hint">未注册手机号验证成功后将创建商城账户。</p>}
        <button className="primary-action" disabled={pending || !challenge || challengePhone !== phone} type="submit">{pending ? "正在处理" : "验证并登录"}</button>
      </form>}
      <p className="auth-switch"><Link href="/">返回商城</Link></p>
    </section>
    <aside className="auth-context"><div><h2>自营好物，安心选购</h2><p>商品由平台统一运营。订单、售后和账户服务，在网页和小程序中保持一致。</p></div></aside>
  </main>;
}
