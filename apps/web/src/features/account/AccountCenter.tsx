"use client";

import type { ConsumerUserRead, SiteProfileRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { webAuthApi } from "@/features/auth";
import { AvatarUploader } from "@/components/uploader/ImageUploader";
import { SiteBrand } from "@/features/site";
import { StoreContent } from "@/features/content";
import { errorMessage } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";

export function AccountCenter({ initialUser, siteProfile }: { initialUser: ConsumerUserRead; siteProfile?: SiteProfileRead }) {
  const router = useRouter();
  const client = useQueryClient();
  const user = useQuery({ queryKey: ["current-user"], queryFn: () => webAuthApi.me(), initialData: initialUser });
  const [sessionPage, setSessionPage] = useState(1);
  const sessions = useQuery({ queryKey: ["login-sessions", sessionPage], queryFn: ({ signal }) => webAuthApi.sessions(signal, sessionPage) });
  const [username, setUsername] = useState(initialUser.username);
  const [name, setName] = useState(initialUser.display_name ?? "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [error, setError] = useState<string>();
  const [success, setSuccess] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<string[]>();
  const [revocationUnknown, setRevocationUnknown] = useState(false);
  function selectSessions(ids: string[] | undefined) {
    if (!revocationUnknown) setConfirm(ids);
  }
  const [removeAvatar, setRemoveAvatar] = useState(false);
  const lock = useRef(false);
  async function revokeSelected() {
    if (lock.current || !confirm) return;
    lock.current = true; setBusy(true); setError(undefined); setSuccess(undefined);
    try {
      const result = revocationUnknown ? await webAuthApi.revocationStatus(confirm) : await webAuthApi.revokeSessions(confirm);
      if (result.sessions.some((item) => item.state === "active")) {
        setRevocationUnknown(false);
        setError("原集合仍有有效会话，可再次确认撤销原集合。");
      } else if (result.sessions.some((item) => item.state === "not_found")) {
        setRevocationUnknown(true);
        setError("部分原会话无法核对，请刷新设备列表后联系平台确认。");
      } else {
        setRevocationUnknown(false); setConfirm(undefined); setSuccess("指定设备已失效");
        await client.invalidateQueries({ queryKey: ["login-sessions"] });
      }
    } catch (caught) { setRevocationUnknown(true); setError(`${errorMessage(caught)}。请先查询原集合状态。`); }
    finally { lock.current = false; setBusy(false); }
  }
  async function act(operation: () => Promise<unknown>, message: string) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(undefined); setSuccess(undefined);
    try {
      await operation(); setSuccess(message); setConfirm(undefined); setRemoveAvatar(false);
      await client.invalidateQueries({ queryKey: ["current-user"] });
      await client.invalidateQueries({ queryKey: ["login-sessions"] });
    } catch (caught) { setError(errorMessage(caught)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <main className="account-shell">
    <header className="home-header"><SiteBrand profile={siteProfile} /><nav><Link href="/orders">我的订单</Link> · <Link href="/addresses">收货地址</Link> · <Link href="/cart">购物车</Link></nav></header>
    <section className="shop-container">
      <h1>我的账户</h1>
      <nav className="shop-row">
        <Link href="/direct/member">會員直購摘要與積分明細</Link>
        <Link href="/direct/orders">我的直購訂單</Link>
        <Link href="/feedback">交易反饋板</Link>
        <Link href="/help">幫助與聯繫客服</Link>
      </nav>
      <StoreContent placement="mine" />
      {error && <p role="alert" className="form-alert">{error}</p>}
      {success && <p role="status" className="form-success">{success}</p>}
      {user.error && <p role="alert">资料更新失败：{errorMessage(user.error)} <button onClick={() => void user.refetch()}>重试</button></p>}
      <div className="shop-panel">
        <h2>個人資料</h2>
        <p>當前用戶名：{user.data.username}</p>
        <p>已驗證手機號：{user.data.phone_masked ?? "未綁定"}（如需更換手機號請聯繫客服）</p>
        <AvatarUploader value={user.data.avatar} disabled={busy} onUploaded={(asset) => void act(() => webAuthApi.updateAvatar(asset.id), "頭像已更新")} />
        {user.data.avatar && <button className="secondary-action" disabled={busy} onClick={() => setRemoveAvatar(true)}>移除頭像</button>}
        {removeAvatar && <div className="form-alert" role="alert"><span>確定移除已保存的頭像？</span><button disabled={busy} onClick={() => void act(() => webAuthApi.updateAvatar(null), "頭像已移除")}>確定</button><button disabled={busy} onClick={() => setRemoveAvatar(false)}>取消</button></div>}
        <form
          className="settings-form"
          onSubmit={(event) => {
            event.preventDefault();
            const normalizedUsername = username.trim().toLowerCase();
            if (!/^[a-z0-9_]{3,30}$/.test(normalizedUsername)) {
              setError("用戶名須為 3 至 30 位英文字母、數字或下劃線");
              return;
            }
            void act(
              () =>
                webAuthApi.update({
                  username: normalizedUsername,
                  display_name: name.trim() || normalizedUsername,
                }),
              "個人資料已保存",
            );
          }}
        >
          <label htmlFor="profile-username">用戶名</label>
          <input id="profile-username" minLength={3} maxLength={30} required value={username} onChange={(event) => setUsername(event.target.value)} disabled={busy} />
          <label htmlFor="display-name">暱稱</label>
          <input id="display-name" maxLength={100} required value={name} onChange={(event) => setName(event.target.value)} disabled={busy} />
          <button className="primary-action" disabled={busy}>保存資料</button>
        </form>
      </div>
      <div className="shop-panel">
        <h2>修改登錄密碼</h2>
        <form
          className="settings-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (newPassword.length < 6 || newPassword.length > 30) {
              setError("新密碼長度須為 6 至 30 位");
              return;
            }
            if (newPassword !== confirmNewPassword) {
              setError("兩次輸入的新密碼不一致");
              return;
            }
            void act(async () => {
              await webAuthApi.changePassword({ current_password: currentPassword, new_password: newPassword });
              setCurrentPassword("");
              setNewPassword("");
              setConfirmNewPassword("");
            }, "登錄密碼已更新，其他設備已自動下線");
          }}
        >
          <label htmlFor="current-password">當前密碼</label>
          <input id="current-password" type="password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} disabled={busy} />
          <label htmlFor="new-password">新密碼（6 至 30 位）</label>
          <input id="new-password" type="password" autoComplete="new-password" minLength={6} maxLength={30} required value={newPassword} onChange={(event) => setNewPassword(event.target.value)} disabled={busy} />
          <label htmlFor="confirm-new-password">確認新密碼</label>
          <input id="confirm-new-password" type="password" autoComplete="new-password" minLength={6} maxLength={30} required value={confirmNewPassword} onChange={(event) => setConfirmNewPassword(event.target.value)} disabled={busy} />
          <button className="primary-action" disabled={busy}>確認修改密碼</button>
        </form>
      </div>
      <div className="shop-panel"><h2>登录设备</h2>
        {sessions.isPending && <p role="status">正在读取登录设备</p>}
        {sessions.error && <p role="alert">{errorMessage(sessions.error)} <button onClick={() => void sessions.refetch()}>重试</button></p>}
        {sessions.data?.items.map((item) => <div key={item.id} className="shop-row"><div><strong>{item.device_name ?? "登录设备"}{item.is_current ? "（当前设备）" : ""}</strong><p>{item.ip_masked} · {formatDateTime(item.last_seen_at)} · {{ active: "有效", expired: "已过期", revoked: "已撤销" }[item.state]}</p></div>{!item.is_current && item.state === "active" && <button disabled={busy || revocationUnknown} onClick={() => selectSessions([item.id])}>撤销登录</button>}</div>)}
        {sessions.data && sessions.data.items.length === 0 && <p>暂无登录设备记录</p>}
        <div className="shop-pagination"><button disabled={busy || revocationUnknown || sessions.isFetching || sessionPage <= 1} onClick={() => { setSessionPage(sessionPage - 1); selectSessions(undefined); }}>上一页</button><span>第 {sessionPage} 页</span><button disabled={busy || revocationUnknown || sessions.isFetching || !sessions.data || sessionPage >= sessions.data.total_pages} onClick={() => { setSessionPage(sessionPage + 1); selectSessions(undefined); }}>下一页</button></div>
        {!!sessions.data?.other_active_ids.length && <button disabled={busy || revocationUnknown} className="secondary-action" onClick={() => selectSessions(sessions.data.other_active_ids)}>撤销所列其他设备</button>}
        {confirm && <div className="form-alert" role="alert"><span>已选 {confirm.length} 个设备，撤销后需重新登录。</span><button disabled={busy} onClick={() => void revokeSelected()}>{revocationUnknown ? "查询原集合状态" : "确定撤销"}</button><button disabled={busy || revocationUnknown} onClick={() => setConfirm(undefined)}>取消</button></div>}
      </div>
      <div className="shop-panel"><h2>账户服务</h2><p>需要注销账户时，请联系平台客服核对订单、售后与剩余权益。</p><button className="secondary-action" disabled={busy} onClick={() => void act(async () => { await webAuthApi.logout(); client.clear(); router.replace("/login"); router.refresh(); }, "已退出登录")}>退出登录</button></div>
    </section>
  </main>;
}
