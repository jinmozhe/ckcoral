"use client";

import type { SiteProfileRead } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { SiteBrand } from "@/features/site";
import { errorMessage, isSessionError } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";
import { directEngagementApi } from "./directApi";

export function DirectMemberView({ siteProfile }: { siteProfile?: SiteProfileRead }) {
  const [ledgerPage, setLedgerPage] = useState(1);

  const summaryQuery = useQuery({
    queryKey: ["direct-me-summary"],
    queryFn: () => directEngagementApi.summary(),
  });

  const ledgersQuery = useQuery({
    queryKey: ["direct-me-points-ledgers", ledgerPage],
    queryFn: () => directEngagementApi.pointsLedgers({ page: ledgerPage, page_size: 20 }),
    enabled: summaryQuery.isSuccess,
  });

  const needLogin = isSessionError(summaryQuery.error);

  return (
    <main className="account-shell">
      <header className="home-header">
        <SiteBrand profile={siteProfile} />
        <nav>
          <Link href="/direct">直購首頁</Link> · <Link href="/direct/orders">我的直購訂單</Link> ·{" "}
          <Link href="/feedback">交易反饋板</Link> · <Link href="/account">賬號設置</Link>
        </nav>
      </header>

      <section className="shop-container">
        <h1>會員直購中心</h1>

        {needLogin && (
          <div className="shop-panel">
            <p>請先登錄會員賬號以查看個人等級進度、待交易單匯總與積分明細。</p>
            <Link className="primary-action" href="/login?next=%2Fdirect%2Fmember">
              前往登錄
            </Link>
          </div>
        )}

        {summaryQuery.error && !needLogin && (
          <p className="form-alert" role="alert">
            載入會員直購摘要失敗：{errorMessage(summaryQuery.error)}
          </p>
        )}

        {summaryQuery.data && (
          <>
            <div className="shop-panel">
              <h2>會員等級與積分概覽</h2>
              <p>會員賬號：{summaryQuery.data.username}</p>
              <p>
                當前等級：{summaryQuery.data.level_name ?? "普通會員"}（直購折扣係數{" "}
                {summaryQuery.data.discount_factor}）
              </p>
              <p>可用積分：{summaryQuery.data.available_points} 分（下單時自動 1 積分抵 1 HKD）</p>
              <p>
                累計已完成直購：{summaryQuery.data.completed_direct_count} 單，累計實付 HKD{" "}
                {summaryQuery.data.completed_direct_amount}
              </p>
              {summaryQuery.data.next_level_name && summaryQuery.data.next_level_threshold !== null ? (
                <p>
                  下一等級：{summaryQuery.data.next_level_name}（升級門檻 HKD{" "}
                  {summaryQuery.data.next_level_threshold}，還差 HKD{" "}
                  {summaryQuery.data.amount_to_next_level ?? "0.00"}）
                </p>
              ) : (
                <p>您目前已達最高會員等級。</p>
              )}
            </div>

            <div className="shop-panel">
              <h2>全部待交易直購單匯總</h2>
              <p>待交易單數：{summaryQuery.data.pending_order_count} 筆</p>
              <p>商品原價合計：HKD {summaryQuery.data.pending_original_amount}</p>
              <p>會員折扣優惠：-HKD {summaryQuery.data.pending_member_discount_amount}</p>
              <p>已抵扣積分：{summaryQuery.data.pending_points_deducted} 分</p>
              <p>
                <strong>當面交收總待付現金：HKD {summaryQuery.data.pending_cash_payable_amount}</strong>
              </p>
              <p>
                <Link href="/direct/orders">查看全部直購訂單詳情 →</Link>
              </p>
            </div>

            <div className="shop-panel">
              <h2>最近 10 筆待交易單</h2>
              {summaryQuery.data.recent_pending_orders.length === 0 ? (
                <p>暫無待交易訂單。</p>
              ) : (
                <ul className="shop-list">
                  {summaryQuery.data.recent_pending_orders.map((order) => (
                    <li key={order.id} className="shop-list-item">
                      <div>
                        <strong>{order.order_no ?? order.id}</strong> · {order.goods_sn ?? "-"} ·{" "}
                        {order.product_name ?? "直購商品"}
                        {order.purchase_mode === "normal_goods" || (order.quantity ?? 1) > 1
                          ? ` × ${order.quantity ?? 1} 件`
                          : ""}
                      </div>
                      <div>
                        原價 HKD {order.original_amount} / 會員優惠 HKD {order.rank_discount_amount} / 積分抵扣{" "}
                        {order.points_used} / <strong>待付 HKD {order.total_amount}</strong>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="shop-panel">
              <h2>積分收支明細</h2>
              {ledgersQuery.error && (
                <p className="form-alert" role="alert">
                  載入積分流水失敗：{errorMessage(ledgersQuery.error)}
                </p>
              )}
              {ledgersQuery.data && ledgersQuery.data.items.length === 0 && <p>暫無積分變動記錄。</p>}
              {ledgersQuery.data && ledgersQuery.data.items.length > 0 && (
                <>
                  <ul className="shop-list">
                    {ledgersQuery.data.items.map((item) => (
                      <li key={item.id} className="shop-list-item">
                        <div>
                          <strong>{item.rule_label}</strong>
                          {item.order_no ? `（訂單 ${item.order_no}）` : ""}
                        </div>
                        <div>
                          變動：{item.available_delta > 0 ? `+${item.available_delta}` : item.available_delta} 分
                          {item.balance_after !== null && item.balance_after !== undefined
                            ? ` · 結餘 ${item.balance_after} 分`
                            : ""}{" "}
                          · {formatDateTime(item.created_at)}
                        </div>
                      </li>
                    ))}
                  </ul>
                  <div className="shop-row">
                    <button
                      type="button"
                      className="secondary-action"
                      disabled={ledgerPage <= 1}
                      onClick={() => setLedgerPage((prev) => Math.max(1, prev - 1))}
                    >
                      上一頁
                    </button>
                    <span>
                      第 {ledgersQuery.data.page} / {Math.max(1, ledgersQuery.data.total_pages)} 頁
                    </span>
                    <button
                      type="button"
                      className="secondary-action"
                      disabled={ledgerPage >= ledgersQuery.data.total_pages}
                      onClick={() => setLedgerPage((prev) => prev + 1)}
                    >
                      下一頁
                    </button>
                  </div>
                </>
              )}
            </div>
          </>
        )}
      </section>
    </main>
  );
}
