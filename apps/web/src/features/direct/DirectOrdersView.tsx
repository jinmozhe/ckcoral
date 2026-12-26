"use client";

import type { DirectOrderRead, SiteProfileRead } from "@ckcoral/api-client";

type DirectOrderStatus = DirectOrderRead["status"];
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { SiteBrand } from "@/features/site";
import { errorMessage } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";
import { directApi } from "./api";

const STATUS_LABELS: Record<DirectOrderStatus, string> = {
  pending_meetup: "待交易",
  completed: "已完成",
  cancelled: "已取消",
};

export function DirectOrdersView({ siteProfile }: { siteProfile?: SiteProfileRead }) {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<DirectOrderStatus | undefined>(undefined);

  const query = useQuery({
    queryKey: ["my-direct-orders", page, status],
    queryFn: () => directApi.myOrders({ page, page_size: 20, status }),
  });

  return (
    <main className="account-shell">
      <header className="home-header">
        <SiteBrand profile={siteProfile} />
        <nav>
          <Link href="/direct">直購首頁</Link> · <Link href="/account">會員中心</Link>
        </nav>
      </header>
      <section className="shop-container">
        <h1>我的直購訂單</h1>
        <p className="field-hint">直購訂單為線下當面交收模式；如需取消待交易訂單，請直接聯繫 CK 客服協助處理。</p>

        <div className="shop-row">
          {(
            [
              { label: "全部", value: undefined },
              { label: "待交易", value: "pending_meetup" },
              { label: "已完成", value: "completed" },
              { label: "已取消", value: "cancelled" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.label}
              type="button"
              className={status === tab.value ? "primary-action" : "secondary-action"}
              onClick={() => {
                setStatus(tab.value);
                setPage(1);
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {query.isPending && <p role="status">正在載入訂單...</p>}
        {query.error && (
          <p role="alert" className="form-alert">
            {errorMessage(query.error)}
          </p>
        )}
        {query.data && query.data.items.length === 0 && <p>暫無相關直購訂單。</p>}

        {query.data?.items.map((order) => (
          <article key={order.id} className="shop-panel">
            <div className="shop-row" style={{ justifyContent: "space-between" }}>
              <strong>單號：{order.order_no ?? order.id}</strong>
              <span>{STATUS_LABELS[order.status]}</span>
            </div>
            <p>
              貨號：{order.goods_sn ?? "-"} · {order.product_name ?? ""}
              {order.purchase_mode === "normal_goods" || (order.quantity ?? 1) > 1
                ? ` · 單價 ${order.currency} ${order.unit_price} × ${order.quantity ?? 1} 件`
                : ""}
            </p>
            <p>
              原價 {order.currency} {order.original_amount} · 會員優惠 -{order.rank_discount_amount} · 積分抵扣{" "}
              {order.points_used} 分（-{order.points_discount_amount}）· 待交易/實付額{" "}
              <strong>
                {order.currency} {order.total_amount}
              </strong>
            </p>
            <p className="field-hint">下單時間：{formatDateTime(order.created_at)}</p>
          </article>
        ))}

        {query.data && query.data.total_pages > 1 && (
          <div className="shop-pagination">
            <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              上一頁
            </button>
            <span>
              第 {page} / {query.data.total_pages} 頁
            </span>
            <button type="button" disabled={page >= query.data.total_pages} onClick={() => setPage(page + 1)}>
              下一頁
            </button>
          </div>
        )}
      </section>
    </main>
  );
}
