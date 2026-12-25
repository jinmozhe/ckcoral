"use client";

import type { FormEvent } from "react";
import type { SiteProfileRead, SmsChallengeRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { SiteBrand } from "@/features/site";
import { errorMessage } from "@/lib/api/http";
import { webAuthApi } from "./api";

type AuthMode = "login" | "register" | "reset";
type AreaCode = "+852" | "+86";

function formatE164Phone(areaCode: AreaCode, rawPhone: string): string | null {
  const cleaned = rawPhone.trim();
  if (areaCode === "+852" && /^[0-9]{8}$/.test(cleaned)) return `+852${cleaned}`;
  if (areaCode === "+86" && /^1[3-9][0-9]{9}$/.test(cleaned)) return `+86${cleaned}`;
  return null;
}

function resolveSafeNext(): string {
  const next = new globalThis.URLSearchParams(window.location.search).get("next");
  if (
    next &&
    /^\/(account|products|orders|addresses|benefits|pages|help)(\/|\?|$)/.test(next) &&
    !next.includes("\\")
  ) {
    return next;
  }
  return "/account";
}

export function AuthForm({
  mode = "login",
  siteProfile,
}: {
  mode?: AuthMode;
  registrationEnabled?: boolean;
  siteProfile?: SiteProfileRead;
}) {
  const router = useRouter();
  const client = useQueryClient();
  const capabilities = useQuery({ queryKey: ["web-capabilities"], queryFn: webAuthApi.capabilities });
  const termsQuery = useQuery({
    queryKey: ["public-page", "term"],
    queryFn: () => webAuthApi.publicPage("term"),
    enabled: mode === "register",
    retry: false,
  });

  const [loginMethod, setLoginMethod] = useState<"password" | "sms">("password");
  const [identifier, setIdentifier] = useState("");
  const [areaCode, setAreaCode] = useState<AreaCode>("+852");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [agreedTerms, setAgreedTerms] = useState(false);

  const [challenge, setChallenge] = useState<SmsChallengeRead>();
  const [challengePhone, setChallengePhone] = useState("");
  const [remaining, setRemaining] = useState(0);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const [success, setSuccess] = useState<string>();
  const busy = useRef(false);

  useEffect(() => {
    if (!remaining) return;
    const timer = globalThis.setTimeout(() => setRemaining((value) => Math.max(0, value - 1)), 1000);
    return () => globalThis.clearTimeout(timer);
  }, [remaining]);

  async function sendSms(purpose: "login" | "register" | "reset_password") {
    if (busy.current || remaining > 0) return;
    const e164 = formatE164Phone(areaCode, phone);
    if (!e164) {
      setError(areaCode === "+852" ? "請輸入 8 位香港手機號碼" : "請輸入有效的 11 位手機號碼");
      return;
    }
    busy.current = true;
    setPending(true);
    setError(undefined);
    setSuccess(undefined);
    setChallenge(undefined);
    try {
      const result = await webAuthApi.sendSms(e164, purpose);
      if (!Number.isInteger(result.retry_after) || (result.retry_after ?? 0) <= 0) {
        throw new Error("驗證碼響應無效，請稍後重試");
      }
      setChallenge(result);
      setChallengePhone(e164);
      setRemaining(result.retry_after ?? 60);
      setCode("");
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  async function handlePasswordLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(undefined);
    try {
      await webAuthApi.passwordLogin({ identifier: identifier.trim(), password });
      client.clear();
      router.replace(resolveSafeNext());
      router.refresh();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  async function handleSmsLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const e164 = formatE164Phone(areaCode, phone);
    if (busy.current || !challenge || !e164 || challengePhone !== e164) return;
    busy.current = true;
    setPending(true);
    setError(undefined);
    try {
      await webAuthApi.login({ phone: e164, challenge_id: challenge.challenge_id, code });
      client.clear();
      router.replace(resolveSafeNext());
      router.refresh();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  async function handleRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const e164 = formatE164Phone(areaCode, phone);
    if (busy.current || !challenge || !e164 || challengePhone !== e164) return;
    if (!/^[a-zA-Z0-9_]{3,30}$/.test(username.trim())) {
      setError("用戶名須為 3 至 30 位英文字母、數字或下劃線");
      return;
    }
    if (password.length < 6 || password.length > 30) {
      setError("密碼長度須為 6 至 30 位");
      return;
    }
    if (password !== confirmPassword) {
      setError("兩次輸入的密碼不一致");
      return;
    }
    if (!agreedTerms) {
      setError("請先閱讀並勾選同意會員注冊服務協議");
      return;
    }
    if (!termsQuery.data) {
      setError("注冊協議尚未載入或未配置，暫不可提交注冊");
      return;
    }
    busy.current = true;
    setPending(true);
    setError(undefined);
    try {
      await webAuthApi.register({
        phone: e164,
        challenge_id: challenge.challenge_id,
        code,
        username: username.trim().toLowerCase(),
        password,
        agreed_terms: true,
        agreed_terms_version: termsQuery.data.version,
      });
      client.clear();
      router.replace("/account");
      router.refresh();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  async function handleResetPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const e164 = formatE164Phone(areaCode, phone);
    if (busy.current || !challenge || !e164 || challengePhone !== e164) return;
    if (password.length < 6 || password.length > 30) {
      setError("新密碼長度須為 6 至 30 位");
      return;
    }
    if (password !== confirmPassword) {
      setError("兩次輸入的新密碼不一致");
      return;
    }
    busy.current = true;
    setPending(true);
    setError(undefined);
    setSuccess(undefined);
    try {
      await webAuthApi.passwordReset({
        phone: e164,
        challenge_id: challenge.challenge_id,
        code,
        new_password: password,
      });
      setSuccess("密碼已重設，請使用新密碼登錄。");
      setPassword("");
      setConfirmPassword("");
      setCode("");
      setChallenge(undefined);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  const passwordLoginEnabled = capabilities.data?.password_login_enabled ?? true;
  const smsEnabled = capabilities.data?.login_enabled ?? false;
  const registrationEnabled = capabilities.data?.registration_enabled ?? false;

  const heading =
    mode === "register"
      ? { title: "會員注冊", desc: "使用香港或內地手機號碼完成短信驗證注冊，開始選購現貨珊瑚。" }
      : mode === "reset"
        ? { title: "找回密碼", desc: "透過已登記的手機號碼收取短信驗證碼重設登錄密碼。" }
        : { title: "會員登錄", desc: "使用用戶名或手機號碼登錄 CK Coral 會員商城（HKD 港幣結算）。" };

  return (
    <main className="auth-shell">
      <section className="auth-panel" aria-labelledby="auth-title">
        <SiteBrand profile={siteProfile} />
        <div className="auth-heading">
          <h1 id="auth-title">{heading.title}</h1>
          <p>{heading.desc}</p>
        </div>

        {capabilities.isPending && <p role="status">正在確認登錄服務狀態...</p>}
        {capabilities.error && (
          <div role="alert" className="form-alert">
            {errorMessage(capabilities.error)}{" "}
            <button type="button" onClick={() => void capabilities.refetch()}>
              重試
            </button>
          </div>
        )}
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}
        {success && (
          <div className="form-success" role="status">
            {success} <Link href="/login">前往登錄</Link>
          </div>
        )}

        {mode === "login" && capabilities.data && (
          <>
            {passwordLoginEnabled && smsEnabled && (
              <div className="shop-row">
                <button
                  type="button"
                  className={loginMethod === "password" ? "primary-action" : "secondary-action"}
                  onClick={() => {
                    setLoginMethod("password");
                    setError(undefined);
                  }}
                >
                  密碼登錄
                </button>
                <button
                  type="button"
                  className={loginMethod === "sms" ? "primary-action" : "secondary-action"}
                  onClick={() => {
                    setLoginMethod("sms");
                    setError(undefined);
                  }}
                >
                  短信驗證碼登錄
                </button>
              </div>
            )}

            {!passwordLoginEnabled && !smsEnabled && (
              <p role="status">網頁登錄尚未開放，請稍後再試或聯繫客服。</p>
            )}

            {passwordLoginEnabled && (loginMethod === "password" || !smsEnabled) && (
              <form className="auth-form" onSubmit={handlePasswordLogin}>
                <label htmlFor="identifier">用戶名或手機號碼</label>
                <input
                  id="identifier"
                  autoComplete="username"
                  maxLength={64}
                  required
                  placeholder="用戶名或 8 位香港手機號"
                  value={identifier}
                  disabled={pending}
                  onChange={(event) => setIdentifier(event.target.value)}
                />
                <label htmlFor="login-password">登錄密碼</label>
                <input
                  id="login-password"
                  type="password"
                  autoComplete="current-password"
                  maxLength={64}
                  required
                  value={password}
                  disabled={pending}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <button className="primary-action" disabled={pending} type="submit">
                  {pending ? "正在登錄..." : "立即登錄"}
                </button>
              </form>
            )}

            {smsEnabled && loginMethod === "sms" && (
              <form className="auth-form" onSubmit={handleSmsLogin}>
                <label htmlFor="sms-area">區號與手機號碼</label>
                <div className="shop-row">
                  <select
                    id="sms-area"
                    value={areaCode}
                    disabled={pending}
                    onChange={(event) => {
                      setAreaCode(event.target.value as AreaCode);
                      setChallenge(undefined);
                    }}
                  >
                    <option value="+852">香港 +852</option>
                    <option value="+86">內地 +86</option>
                  </select>
                  <input
                    id="sms-phone"
                    autoComplete="tel-national"
                    inputMode="tel"
                    maxLength={areaCode === "+852" ? 8 : 11}
                    required
                    placeholder={areaCode === "+852" ? "8 位香港手機號" : "11 位手機號"}
                    value={phone}
                    disabled={pending}
                    onChange={(event) => {
                      setPhone(event.target.value);
                      setChallenge(undefined);
                    }}
                  />
                </div>
                <button
                  type="button"
                  className="secondary-action"
                  disabled={pending || remaining > 0}
                  onClick={() => void sendSms("login")}
                >
                  {remaining ? `${remaining} 秒後重新獲取` : "獲取驗證碼"}
                </button>
                {challenge && <p role="status">驗證碼已發送，5 分鐘內有效。</p>}
                <label htmlFor="sms-code">短信驗證碼</label>
                <input
                  id="sms-code"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={code}
                  disabled={pending}
                  onChange={(event) => setCode(event.target.value)}
                />
                <button
                  className="primary-action"
                  disabled={pending || !challenge || challengePhone !== formatE164Phone(areaCode, phone)}
                  type="submit"
                >
                  {pending ? "正在驗證..." : "驗證並登錄"}
                </button>
              </form>
            )}

            <p className="auth-switch">
              <Link href="/register">注冊新會員</Link> · <Link href="/forgot-password">忘記密碼</Link> ·{" "}
              <Link href="/">返回商城</Link>
            </p>
          </>
        )}

        {mode === "register" && capabilities.data && (
          <>
            {!registrationEnabled ? (
              <p role="status">目前尚未開放新會員注冊，請聯繫客服協助開通。</p>
            ) : (
              <form className="auth-form" onSubmit={handleRegister}>
                <label htmlFor="reg-area">手機號碼</label>
                <div className="shop-row">
                  <select
                    id="reg-area"
                    value={areaCode}
                    disabled={pending}
                    onChange={(event) => {
                      setAreaCode(event.target.value as AreaCode);
                      setChallenge(undefined);
                    }}
                  >
                    <option value="+852">香港 +852</option>
                    <option value="+86">內地 +86</option>
                  </select>
                  <input
                    id="reg-phone"
                    autoComplete="tel-national"
                    inputMode="tel"
                    maxLength={areaCode === "+852" ? 8 : 11}
                    required
                    placeholder={areaCode === "+852" ? "8 位香港手機號" : "11 位手機號"}
                    value={phone}
                    disabled={pending}
                    onChange={(event) => {
                      setPhone(event.target.value);
                      setChallenge(undefined);
                    }}
                  />
                </div>
                <button
                  type="button"
                  className="secondary-action"
                  disabled={pending || remaining > 0}
                  onClick={() => void sendSms("register")}
                >
                  {remaining ? `${remaining} 秒後重新獲取` : "獲取注冊驗證碼"}
                </button>
                {challenge && <p role="status">驗證碼已發送，5 分鐘內有效。</p>}

                <label htmlFor="reg-code">短信驗證碼</label>
                <input
                  id="reg-code"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={code}
                  disabled={pending}
                  onChange={(event) => setCode(event.target.value)}
                />

                <label htmlFor="reg-username">用戶名（3 至 30 位英文字母、數字或下劃線）</label>
                <input
                  id="reg-username"
                  autoComplete="username"
                  minLength={3}
                  maxLength={30}
                  required
                  value={username}
                  disabled={pending}
                  onChange={(event) => setUsername(event.target.value)}
                />

                <label htmlFor="reg-password">設置密碼（6 至 30 位）</label>
                <input
                  id="reg-password"
                  type="password"
                  autoComplete="new-password"
                  minLength={6}
                  maxLength={30}
                  required
                  value={password}
                  disabled={pending}
                  onChange={(event) => setPassword(event.target.value)}
                />

                <label htmlFor="reg-password-confirm">確認密碼</label>
                <input
                  id="reg-password-confirm"
                  type="password"
                  autoComplete="new-password"
                  minLength={6}
                  maxLength={30}
                  required
                  value={confirmPassword}
                  disabled={pending}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                />

                {termsQuery.isPending && <p role="status">正在讀取注冊協議...</p>}
                {termsQuery.isError && (
                  <p role="alert" className="form-alert">
                    注冊服務協議尚未配置或暫不可讀取，目前無法提交注冊。
                  </p>
                )}
                {termsQuery.data && (
                  <label className="shop-row" htmlFor="reg-terms">
                    <input
                      id="reg-terms"
                      type="checkbox"
                      checked={agreedTerms}
                      disabled={pending}
                      onChange={(event) => setAgreedTerms(event.target.checked)}
                    />
                    <span>
                      我已閱讀並同意{" "}
                      <Link href="/pages/term" target="_blank" rel="noreferrer">
                        《{termsQuery.data.title}》（v{termsQuery.data.version}）
                      </Link>
                    </span>
                  </label>
                )}

                <button
                  className="primary-action"
                  disabled={
                    pending ||
                    !challenge ||
                    challengePhone !== formatE164Phone(areaCode, phone) ||
                    !agreedTerms ||
                    !termsQuery.data
                  }
                  type="submit"
                >
                  {pending ? "正在注冊..." : "確認注冊並登錄"}
                </button>
              </form>
            )}
            <p className="auth-switch">
              已有會員帳號？<Link href="/login">立即登錄</Link> · <Link href="/">返回商城</Link>
            </p>
          </>
        )}

        {mode === "reset" && capabilities.data && (
          <>
            {!smsEnabled ? (
              <p role="status">短信服務尚未開放，如需重設密碼請聯繫客服處理。</p>
            ) : (
              <form className="auth-form" onSubmit={handleResetPassword}>
                <label htmlFor="reset-area">已登記手機號碼</label>
                <div className="shop-row">
                  <select
                    id="reset-area"
                    value={areaCode}
                    disabled={pending}
                    onChange={(event) => {
                      setAreaCode(event.target.value as AreaCode);
                      setChallenge(undefined);
                    }}
                  >
                    <option value="+852">香港 +852</option>
                    <option value="+86">內地 +86</option>
                  </select>
                  <input
                    id="reset-phone"
                    autoComplete="tel-national"
                    inputMode="tel"
                    maxLength={areaCode === "+852" ? 8 : 11}
                    required
                    placeholder={areaCode === "+852" ? "8 位香港手機號" : "11 位手機號"}
                    value={phone}
                    disabled={pending}
                    onChange={(event) => {
                      setPhone(event.target.value);
                      setChallenge(undefined);
                    }}
                  />
                </div>
                <button
                  type="button"
                  className="secondary-action"
                  disabled={pending || remaining > 0}
                  onClick={() => void sendSms("reset_password")}
                >
                  {remaining ? `${remaining} 秒後重新獲取` : "獲取找回驗證碼"}
                </button>
                {challenge && <p role="status">驗證碼已發送，5 分鐘內有效。</p>}

                <label htmlFor="reset-code">短信驗證碼</label>
                <input
                  id="reset-code"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={code}
                  disabled={pending}
                  onChange={(event) => setCode(event.target.value)}
                />

                <label htmlFor="reset-password">新密碼（6 至 30 位）</label>
                <input
                  id="reset-password"
                  type="password"
                  autoComplete="new-password"
                  minLength={6}
                  maxLength={30}
                  required
                  value={password}
                  disabled={pending}
                  onChange={(event) => setPassword(event.target.value)}
                />

                <label htmlFor="reset-password-confirm">確認新密碼</label>
                <input
                  id="reset-password-confirm"
                  type="password"
                  autoComplete="new-password"
                  minLength={6}
                  maxLength={30}
                  required
                  value={confirmPassword}
                  disabled={pending}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                />

                <button
                  className="primary-action"
                  disabled={pending || !challenge || challengePhone !== formatE164Phone(areaCode, phone)}
                  type="submit"
                >
                  {pending ? "正在重設..." : "確認重設密碼"}
                </button>
              </form>
            )}
            <p className="auth-switch">
              <Link href="/login">返回登錄</Link> · <Link href="/">返回商城</Link>
            </p>
          </>
        )}
      </section>

      <aside className="auth-context">
        <div>
          <h2>CK Coral 會員直購商城</h2>
          <p>一物一拍實物挑選，港幣 HKD 計價。會員登錄後可享等級折扣、積分自動抵扣與專屬交收服務。</p>
        </div>
      </aside>
    </main>
  );
}
