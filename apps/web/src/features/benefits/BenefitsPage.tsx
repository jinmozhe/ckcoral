"use client";

import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ConsumerMemberRead, ConsumerPointsRead, ConsumerReferralRead, ConsumerWalletRead, PageResultConsumerCommissionRead, PageResultConsumerPointsLedgerRead, PageResultConsumerWalletLedgerRead, PageResultConsumerWithdrawalRead } from "@ckcoral/api-client";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { webAuthApi } from "@/features/auth";
import { ApiError, errorMessage, webRequest } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";
import { useOperationIntent } from "@/lib/operation-intent";

const memberState: Record<ConsumerMemberRead["state"], string> = { active: "会员等级有效", inactive: "所持等级已停用", no_level: "暂无会员等级", not_opened: "会员资料异常，请联系平台" };
const walletName = { commission: "佣金钱包", consumption: "消费钱包" };
const entryName: Record<string, string> = { commission_settlement: "佣金结算", commission_recovery: "佣金追回", withdrawal_freeze: "提现冻结", withdrawal_release: "提现释放", withdrawal_paid: "提现确认", grant: "积分授予", spend: "积分支出", freeze: "积分冻结", release: "冻结释放", reverse: "积分冲销", expire: "积分到期", frozen: "冻结中", settled: "已结算", recovered: "已追回", requested: "待审核", approved: "审核通过", rejected: "已拒绝", processing: "处理中", succeeded: "已完成", unknown: "结果未知" };
const isInvitation = (value: unknown): value is string => typeof value === "string" && /^[A-Z0-9]{8,16}$/.test(value);

function Pager({ page, pages, busy, change }: { page: number; pages: number; busy: boolean; change: (page: number) => void }) {
  return <div className="shop-pagination"><button disabled={busy || page <= 1} onClick={() => change(page - 1)}>上一页</button><span>第 {page} 页</span><button disabled={busy || page >= pages} onClick={() => change(page + 1)}>下一页</button></div>;
}

function Points() {
  const [page, setPage] = useState(1);
  const account = useQuery({ queryKey: ["points"], queryFn: () => webRequest<ConsumerPointsRead>("/api/v1/users/me/points") });
  const ledger = useQuery({ queryKey: ["points-ledgers", page], enabled: account.data?.state === "opened", queryFn: () => webRequest<PageResultConsumerPointsLedgerRead>(`/api/v1/users/me/points/ledgers?page=${page}&page_size=10`) });
  return <section className="shop-panel"><h2>我的积分</h2><p>积分独立于人民币钱包，兑换和抵扣暂未开放。</p>
    <ShopState pending={account.isPending} error={account.error} retry={() => void account.refetch()} />
    {account.data?.state === "not_opened" && <p role="alert">积分账户异常，请重新登录或联系平台。</p>}
    {account.data?.account && <p>可用 {account.data.account.available_points} · 冻结 {account.data.account.frozen_points} · 追回欠款 {account.data.account.debt_points}</p>}
    {account.data?.state === "opened" && <><ShopState pending={ledger.isPending} error={ledger.error} retry={() => void ledger.refetch()} />
      {ledger.data?.items.map((item) => <div className="shop-row" key={item.id}><span>{entryName[item.entry_type]} · {formatDateTime(item.created_at)}</span><span>可用 {item.available_delta} / 冻结 {item.frozen_delta} / 欠款 {item.debt_delta}</span></div>)}
      {ledger.data?.items.length === 0 && <p>暂无积分流水</p>}
      <Pager page={page} pages={ledger.data?.total_pages ?? 1} busy={ledger.isFetching} change={setPage} /></>}
  </section>;
}

function WalletLedger({ type }: { type: "commission" | "consumption" }) {
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["wallet-ledgers", type, page], queryFn: () => webRequest<PageResultConsumerWalletLedgerRead>(`/api/v1/distribution/me/wallets/${type}/ledgers?page=${page}&page_size=10`) });
  return <section className="shop-panel"><h2>{walletName[type]}流水</h2><ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    {query.data?.items.map((item) => <div key={item.id}><h3>{entryName[item.entry_type]} · {formatDateTime(item.created_at)}</h3><p>可用变化 ¥{item.amount} / 冻结变化 ¥{item.frozen_delta} / 欠款变化 ¥{item.debt_delta}</p><p>变动后：可用 ¥{item.balance_after.available_amount} / 冻结 ¥{item.balance_after.frozen_amount} / 欠款 ¥{item.balance_after.debt_amount}</p></div>)}
    {query.data?.items.length === 0 && <p>暂无流水</p>}<Pager page={page} pages={query.data?.total_pages ?? 1} busy={query.isFetching} change={setPage} />
  </section>;
}

function History({ kind }: { kind: "commissions" | "withdrawals" }) {
  const [page, setPage] = useState(1);
  const commission = useQuery({ queryKey: ["commissions", page], enabled: kind === "commissions", queryFn: () => webRequest<PageResultConsumerCommissionRead>(`/api/v1/distribution/me/commissions?page=${page}&page_size=10`) });
  const withdrawal = useQuery({ queryKey: ["withdrawals", page], enabled: kind === "withdrawals", queryFn: () => webRequest<PageResultConsumerWithdrawalRead>(`/api/v1/distribution/me/withdrawals?page=${page}&page_size=10`) });
  const query = kind === "commissions" ? commission : withdrawal;
  return <section className="shop-panel"><h2>{kind === "commissions" ? "佣金记录" : "历史提现"}</h2><ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    {kind === "commissions" ? commission.data?.items.map((item) => <p key={item.id}>{entryName[item.status]} · ¥{item.amount} · 已追回 ¥{item.recovered_amount} · {formatDateTime(item.frozen_at)}</p>) : withdrawal.data?.items.map((item) => <p key={item.id}>{entryName[item.status]} · ¥{item.amount} · {item.funds_status === "not_confirmed" ? "资金未确认" : item.funds_status === "manual_confirmed" ? "人工确认线下转账" : "渠道已确认"} · {formatDateTime(item.created_at)}</p>)}
    {query.data?.items.length === 0 && <p>暂无记录</p>}<Pager page={page} pages={query.data?.total_pages ?? 1} busy={query.isFetching} change={setPage} />
  </section>;
}

function Referral() {
  const user = useQuery({ queryKey: ["current-user"], queryFn: () => webAuthApi.me() });
  const recovery = useOperationIntent(user.data ? `ckcoral:web:referral:v1:${user.data.id}` : undefined, isInvitation);
  const query = useQuery({ queryKey: ["referral"], queryFn: () => webRequest<ConsumerReferralRead>("/api/v1/distribution/me/referrer") });
  const [code, setCode] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [retry, setRetry] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  async function submit(lookup: boolean) {
    const original = recovery.value ?? code.trim().toUpperCase();
    if (lock.current || !recovery.ready || !isInvitation(original)) return;
    lock.current = true; setBusy(true); setError("");
    try {
      if (!lookup) recovery.save(original);
      const result = lookup
        ? await webRequest<ConsumerReferralRead>(`/api/v1/distribution/me/referrer?invitation_code=${encodeURIComponent(original)}`)
        : await webRequest<ConsumerReferralRead>("/api/v1/distribution/me/referrer", { method: "POST", body: JSON.stringify({ invitation_code: original }) });
      if (result.state === "bound" && result.matches_invitation !== null) {
        recovery.clear(); setConfirm(false); setRetry(false);
        setError(result.matches_invitation ? "服务端已确认原码绑定成功。" : "已绑定其他推荐关系，不能换绑。");
      } else if (lookup) setRetry(true);
      await query.refetch();
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "DISTRIBUTION_REFERRAL_REJECTED" && [404, 409].includes(caught.status)) recovery.clear();
      setError(errorMessage(caught));
    } finally { lock.current = false; setBusy(false); }
  }
  return <section className="shop-panel"><h2>推荐与分享</h2><ShopState pending={query.isPending || user.isPending} error={query.error ?? user.error} retry={() => { void query.refetch(); void user.refetch(); }} />
    {query.data?.invitation_code && <p>我的推荐码：<strong>{query.data.invitation_code}</strong></p>}
    <p>推荐关系仅允许本人首次绑定。分享与绑定均不承诺奖励。</p>
    {query.data?.state === "bound" && <p>已绑定推荐关系{query.data.bound_at ? `，绑定于 ${formatDateTime(query.data.bound_at)}` : ""}。</p>}
    {query.data?.state === "not_opened" && <p role="alert">推荐资料异常，请联系平台。</p>}
    {query.data?.state === "unbound" && !recovery.value && <><label htmlFor="referrer-code">推荐人的邀请码</label><input id="referrer-code" maxLength={16} disabled={busy || confirm} value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} /><button disabled={busy || !recovery.ready || !isInvitation(code)} onClick={() => setConfirm(true)}>绑定推荐人</button></>}
    {confirm && !recovery.value && <div role="alert"><p>确定绑定邀请码 {code}？绑定后不能更换。</p><button disabled={busy} onClick={() => void submit(false)}>确定</button><button disabled={busy} onClick={() => setConfirm(false)}>取消</button></div>}
    {recovery.value && <><p>原推荐码 {recovery.value} 的结果尚待核实。</p><button disabled={busy} onClick={() => void submit(true)}>查询原码绑定结果</button>{retry && <button disabled={busy} onClick={() => void submit(false)}>使用原码恢复绑定</button>}</>}
    {(error || recovery.error) && <p role="status">{error || recovery.error}</p>}
  </section>;
}

export function BenefitsPage() {
  const member = useQuery({ queryKey: ["membership"], queryFn: () => webRequest<ConsumerMemberRead>("/api/v1/distribution/me/profile") });
  const wallets = useQuery({ queryKey: ["wallets"], queryFn: () => webRequest<ConsumerWalletRead[]>("/api/v1/distribution/me/wallets") });
  const [tab, setTab] = useState<"commission" | "consumption" | "commissions" | "withdrawals">("commission");
  return <ShopFrame title="会员与资产"><section className="shop-panel"><h2>会员中心</h2><ShopState pending={member.isPending} error={member.error} retry={() => void member.refetch()} />{member.data && <p>{member.data.level_name} · {memberState[member.data.state]}</p>}<p>实际会员价以结算报价为准。</p></section>
    <section className="shop-panel"><h2>我的钱包</h2><ShopState pending={wallets.isPending} error={wallets.error} retry={() => void wallets.refetch()} />{wallets.data?.map((wallet) => <div key={wallet.wallet_type}><h3>{walletName[wallet.wallet_type]}</h3><p>可用 ¥{wallet.available_amount} · 冻结 ¥{wallet.frozen_amount} · 追回欠款 ¥{wallet.debt_amount}</p></div>)}<p>佣金钱包不能购物，消费钱包不能提现，两者禁止互转。充值、消费抵扣和新提现申请暂未开放。</p></section>
    <nav className="shop-row" aria-label="资产记录">{(["commission", "consumption", "commissions", "withdrawals"] as const).map((value) => <button key={value} aria-pressed={tab === value} onClick={() => setTab(value)}>{value === "commission" || value === "consumption" ? `${walletName[value]}流水` : value === "commissions" ? "佣金记录" : "历史提现"}</button>)}</nav>
    {tab === "commission" || tab === "consumption" ? <WalletLedger key={tab} type={tab} /> : <History key={tab} kind={tab} />}
    <Points /><Referral />
  </ShopFrame>;
}
