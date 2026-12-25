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

export function AccountCenter({ initialUser, siteProfile }: { initialUser: ConsumerUserRead; siteProfile?: SiteProfileRead }) {
  const router = useRouter();
  const client = useQueryClient();
  const user = useQuery({ queryKey: ["current-user"], queryFn: () => webAuthApi.me(), initialData: initialUser });
  const [sessionPage, setSessionPage] = useState(1);
  const sessions = useQuery({ queryKey: ["login-sessions", sessionPage], queryFn: ({ signal }) => webAuthApi.sessions(signal, sessionPage) });
  const [name, setName] = useState(initialUser.display_name ?? "");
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
      <nav className="shop-row"><Link href="/benefits">会员、钱包与积分</Link><Link href="/help">帮助与联系客服</Link></nav>
      <StoreContent placement="mine" />
      {error && <p role="alert" className="form-alert">{error}</p>}
      {success && <p role="status" className="form-success">{success}</p>}
      {user.error && <p role="alert">资料更新失败：{errorMessage(user.error)} <button onClick={() => void user.refetch()}>重试</button></p>}
      <div className="shop-panel">
        <h2>个人资料</h2><p>已验证手机号：{user.data.phone_masked ?? "未绑定"}</p>
        <AvatarUploader value={user.data.avatar} disabled={busy} onUploaded={(asset) => void act(() => webAuthApi.updateAvatar(asset.id), "头像已更新")} />
        {user.data.avatar && <button className="secondary-action" disabled={busy} onClick={() => setRemoveAvatar(true)}>移除头像</button>}
        {removeAvatar && <div className="form-alert" role="alert"><span>确定移除已保存的头像？</span><button disabled={busy} onClick={() => void act(() => webAuthApi.updateAvatar(null), "头像已移除")}>确定</button><button disabled={busy} onClick={() => setRemoveAvatar(false)}>取消</button></div>}
        <form className="settings-form" onSubmit={(event) => { event.preventDefault(); void act(() => webAuthApi.update({ display_name: name }), "资料已保存"); }}>
          <label htmlFor="display-name">昵称</label><input id="display-name" maxLength={100} required value={name} onChange={(event) => setName(event.target.value)} disabled={busy} />
          <button className="primary-action" disabled={busy}>保存资料</button>
        </form>
      </div>
      <div className="shop-panel"><h2>登录设备</h2>
        {sessions.isPending && <p role="status">正在读取登录设备</p>}
        {sessions.error && <p role="alert">{errorMessage(sessions.error)} <button onClick={() => void sessions.refetch()}>重试</button></p>}
        {sessions.data?.items.map((item) => <div key={item.id} className="shop-row"><div><strong>{item.device_name ?? "登录设备"}{item.is_current ? "（当前设备）" : ""}</strong><p>{item.ip_masked} · {new Date(item.last_seen_at).toLocaleString("zh-CN")} · {{ active: "有效", expired: "已过期", revoked: "已撤销" }[item.state]}</p></div>{!item.is_current && item.state === "active" && <button disabled={busy || revocationUnknown} onClick={() => selectSessions([item.id])}>撤销登录</button>}</div>)}
        {sessions.data && sessions.data.items.length === 0 && <p>暂无登录设备记录</p>}
        <div className="shop-pagination"><button disabled={busy || revocationUnknown || sessions.isFetching || sessionPage <= 1} onClick={() => { setSessionPage(sessionPage - 1); selectSessions(undefined); }}>上一页</button><span>第 {sessionPage} 页</span><button disabled={busy || revocationUnknown || sessions.isFetching || !sessions.data || sessionPage >= sessions.data.total_pages} onClick={() => { setSessionPage(sessionPage + 1); selectSessions(undefined); }}>下一页</button></div>
        {!!sessions.data?.other_active_ids.length && <button disabled={busy || revocationUnknown} className="secondary-action" onClick={() => selectSessions(sessions.data.other_active_ids)}>撤销所列其他设备</button>}
        {confirm && <div className="form-alert" role="alert"><span>已选 {confirm.length} 个设备，撤销后需重新登录。</span><button disabled={busy} onClick={() => void revokeSelected()}>{revocationUnknown ? "查询原集合状态" : "确定撤销"}</button><button disabled={busy || revocationUnknown} onClick={() => setConfirm(undefined)}>取消</button></div>}
      </div>
      <div className="shop-panel"><h2>账户服务</h2><p>需要注销账户时，请联系平台客服核对订单、售后与剩余权益。</p><button className="secondary-action" disabled={busy} onClick={() => void act(async () => { await webAuthApi.logout(); client.clear(); router.replace("/login"); router.refresh(); }, "已退出登录")}>退出登录</button></div>
    </section>
  </main>;
}
