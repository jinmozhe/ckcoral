"use client";

import type { ConsumerTradeOrderRead, PaymentAttemptCreate, PaymentAttemptRead } from "@ckcoral/api-client";
import { QRCodeSVG } from "@rc-component/qrcode";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { shopApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";
import { webAuthApi } from "@/features/auth";
import { isPaymentIntent, isRefundIntent, useOperationIntent } from "@/lib/operation-intent";
import { OrderReviews } from "./OrderReviews";

const statuses: Record<ConsumerTradeOrderRead["display_status"], string> = {
  pending_payment: "待付款", cancelled: "已取消", awaiting_fulfillment: "待履约", awaiting_shipment: "待发货",
  awaiting_delivery: "待交付", shipped: "待收货", delivered: "已完成", refund_completed: "已退款",
};

export function OrdersPage() {
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["orders", page], queryFn: () => shopApi.orders(page) });
  return <ShopFrame title="我的订单">
    <ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    {query.data?.items.map((order) => <div className="shop-panel" key={order.id}>
      <div className="shop-row"><strong>{statuses[order.display_status]}</strong><span>{formatDateTime(order.created_at)}</span></div>
      {order.items.map((item) => <p key={item.id}>{item.product_name} × {item.quantity}</p>)}
      <div className="shop-row"><p className="product-price">¥{order.total_amount}</p><Link className="primary-action" href={`/orders/${order.id}`}>查看订单</Link></div>
    </div>)}
    {query.data?.items.length === 0 && <p className="shop-panel">暂无订单，<Link href="/products">去选购商品</Link>。</p>}
    <div className="shop-pagination"><button disabled={page <= 1 || query.isFetching} onClick={() => setPage(page - 1)}>上一页</button><span>第 {page} 页</span><button disabled={!query.data || page >= query.data.total_pages || query.isFetching} onClick={() => setPage(page + 1)}>下一页</button></div>
  </ShopFrame>;
}

function PaymentPanel({ order }: { order: ConsumerTradeOrderRead }) {
  const client = useQueryClient();
  const user = useQuery({ queryKey: ["current-user"], queryFn: () => webAuthApi.me() });
  const recovery = useOperationIntent(user.data ? `ckcoral:web:payment:v1:${user.data.id}:${order.id}` : undefined, isPaymentIntent);
  const status = useQuery({ queryKey: ["payment", order.id], queryFn: () => shopApi.paymentStatus(order.id) });
  const [attempt, setAttempt] = useState<PaymentAttemptRead>();
  const [busy, setBusy] = useState(false);
  const [canRetry, setCanRetry] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  async function pay(tradeType: "native" | "h5", retry = false) {
    if (lock.current || !recovery.ready || (retry ? !canRetry : !!recovery.value)) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const input: PaymentAttemptCreate = retry && recovery.value ? recovery.value : { request_id: (await shopApi.paymentIntent()).request_id, channel: "wechat", trade_type: tradeType };
      recovery.save(input); setCanRetry(false);
      const result = await shopApi.pay(order.id, input);
      setAttempt(result);
      if (result.request_id !== input.request_id) recovery.save({ ...input, request_id: result.request_id });
    } catch (caught) { setError(errorMessage(caught)); }
    finally { lock.current = false; setBusy(false); }
  }
  const payment = status.data?.attempt?.status === "succeeded" ? status.data.attempt : attempt ?? status.data?.attempt;
  return <div className="shop-panel"><h2>微信支付</h2>
    <ShopState pending={status.isPending} error={status.error} retry={() => void status.refetch()} />
    <ShopState pending={user.isPending} error={user.error} retry={() => void user.refetch()} />
    {recovery.error && <p role="alert">{recovery.error}</p>}
    {error && <p role="alert">{error}</p>}
    {status.data && !status.data.web_enabled && <p>网页支付渠道尚未开放，请联系平台。</p>}
    {status.data?.web_enabled && <>
      <div className="shop-row"><button className="primary-action" disabled={busy || !recovery.ready || !!recovery.value || payment?.status === "succeeded"} onClick={() => void pay("native")}>微信扫码支付</button><button className="secondary-action" disabled={busy || !recovery.ready || !!recovery.value || payment?.status === "succeeded"} onClick={() => void pay("h5")}>手机浏览器支付</button></div>
      {payment?.trade_type === "native" && payment.payment_url && payment.status === "pending" && <div><p>请使用微信扫描二维码，付款后点击查询支付结果。</p><QRCodeSVG value={payment.payment_url} size={240} marginSize={4} aria-label="微信支付二维码" /></div>}
      {payment?.trade_type === "h5" && payment.payment_url && payment.status === "pending" && <a className="primary-action" href={payment.payment_url} referrerPolicy="origin">打开微信付款</a>}
      {payment?.payment_url_expires_at && <p>付款链接截止：{formatDateTime(payment.payment_url_expires_at)}。链接到期后请先查询原交易。</p>}
      {payment && <p role="status">{payment.status === "succeeded" ? "付款已确认" : payment.status === "unknown" ? "渠道结果尚未确认，请查询原交易。" : payment.status === "closed" ? "支付已关闭" : payment.unavailable_reason ?? "支付意图已创建，请完成付款并查询结果。"}</p>}
      <button disabled={busy} className="secondary-action" onClick={async () => {
        if (lock.current) return; lock.current = true; setBusy(true); setError("");
        try {
          const result = recovery.value ? await shopApi.paymentByRequest(order.id, recovery.value.request_id) : await shopApi.paymentStatus(order.id);
          setAttempt(result.attempt ?? undefined);
          if (recovery.value && result.attempt && ["closed", "succeeded", "failed", "unavailable"].includes(result.attempt.status)) recovery.clear();
          setCanRetry(!result.attempt && !!recovery.value);
          await client.invalidateQueries({ queryKey: ["order", order.id] });
          await status.refetch();
          if (!result.attempt) setError("尚未找到支付意图，可继续查询或使用原请求恢复。");
        } catch (caught) { setError(errorMessage(caught)); }
        finally { lock.current = false; setBusy(false); }
      }}>查询原支付结果</button>
      {canRetry && recovery.value && <button disabled={busy} onClick={() => void pay(recovery.value?.trade_type === "h5" ? "h5" : "native", true)}>使用原请求恢复支付</button>}
    </>}
  </div>;
}

export function OrderDetailPage({ id }: { id: string }) {
  const user = useQuery({ queryKey: ["current-user"], queryFn: () => webAuthApi.me() });
  const refundRecovery = useOperationIntent(user.data ? `ckcoral:web:refund:v1:${user.data.id}:${id}` : undefined, isRefundIntent);
  const query = useQuery({ queryKey: ["order", id], queryFn: () => shopApi.orderDetail(id) });
  const [refundPage, setRefundPage] = useState(1);
  const refunds = useQuery({ queryKey: ["refunds", id, refundPage], queryFn: () => shopApi.refunds(id, refundPage) });
  const [action, setAction] = useState<"cancel" | "receipt" | "refund">();
  const [reason, setReason] = useState("");
  const refundRequest = refundRecovery.value;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refundUnknown = !!refundRequest;
  const [canRetryRefund, setCanRetryRefund] = useState(false);
  const lock = useRef(false);
  const order = query.data;
  async function perform(retryRefund = false) {
    if (!order || (!action && !retryRefund) || lock.current || ((action === "refund" || retryRefund) && !refundRecovery.ready) || (retryRefund ? !canRetryRefund : refundUnknown)) return;
    lock.current = true; setBusy(true); setError("");
    try {
      if (retryRefund && refundRequest) {
        await shopApi.refund(order.id, refundRequest); refundRecovery.clear(); setCanRetryRefund(false);
      } else if (action === "cancel") await shopApi.cancel(order.id);
      else if (action === "receipt" && order.fulfillment) await shopApi.receipt(order.id, order.fulfillment.revision);
      else if (action === "refund") {
        const request = refundRequest ?? { request_id: (await shopApi.refundIntent()).request_id, reason: reason.trim() };
        refundRecovery.save(request);
        await shopApi.refund(order.id, request);
        refundRecovery.clear();
      }
      setAction(undefined); await query.refetch(); await refunds.refetch();
    } catch (caught) { setError(errorMessage(caught)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <ShopFrame title="订单详情">
    <ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    <ShopState pending={user.isPending} error={user.error} retry={() => void user.refetch()} />
    {refundRecovery.error && <p role="alert">{refundRecovery.error}</p>}
    {error && <p role="alert" className="form-alert">{error}</p>}
    {order && <>
      <div className="shop-panel"><h2>{statuses[order.display_status]}</h2><p>订单号：{order.id}</p>{order.items.map((item) => <p key={item.id}>{item.product_name} · {Object.values(item.specifications).join(" / ")} × {item.quantity} · ¥{item.line_amount}</p>)}<p>商品 ¥{order.items_amount} + 运费 ¥{order.freight_amount}</p><p className="product-price">合计 ¥{order.total_amount}</p>
        {order.address_snapshot && <p>收货信息：{["receiver_name", "mobile", "province", "city", "district", "street_address"].map((key) => String(order.address_snapshot?.[key] ?? "")).join(" ")}</p>}
        {order.fulfillment && <p>配送：{order.fulfillment.carrier} {order.fulfillment.tracking_number}{order.fulfillment.delivery_reference ? ` · ${order.fulfillment.delivery_reference}` : ""}</p>}
        <div className="shop-row">{order.status === "pending_payment" && <button disabled={busy} onClick={() => setAction("cancel")}>取消订单</button>}{order.can_confirm_receipt && <button disabled={busy} onClick={() => setAction("receipt")}>确认收货</button>}{order.can_refund && <button disabled={busy || refundUnknown} onClick={() => setAction("refund")}>申请整单退款</button>}</div>
      </div>
      {action && <div className="shop-panel"><h2>{{ cancel: "确定取消订单？", receipt: "确认已经收到商品？", refund: "申请整单退款" }[action]}</h2>{action === "refund" && <><p>仅支持未发货实物或未交付虚拟商品，退款包含原商品实付及原运费。审核通过后还需渠道执行。</p><label htmlFor="refund-reason">退款原因</label><input id="refund-reason" value={reason} maxLength={300} disabled={busy || !!refundRequest} onChange={(event) => setReason(event.target.value)} /></>}<div className="shop-row"><button disabled={busy || refundUnknown || (action === "refund" && !reason.trim())} onClick={() => void perform()}>确定</button><button disabled={busy} onClick={() => setAction(undefined)}>取消</button></div></div>}
      {refundUnknown && refundRequest && <div role="alert"><p>退款提交结果尚未确认，原请求号 {refundRequest.request_id}。</p><button disabled={busy} onClick={async () => {
        if (lock.current) return; lock.current = true; setBusy(true);
        try {
          const result = await shopApi.refundByRequest(refundRequest.request_id);
          if (result.state === "found") { refundRecovery.clear(); setCanRetryRefund(false); setAction(undefined); await refunds.refetch(); await query.refetch(); }
          else { setCanRetryRefund(true); setError("尚未找到原退款请求，可继续查询或使用原请求恢复。"); }
        } catch (caught) { setError(errorMessage(caught)); }
        finally { lock.current = false; setBusy(false); }
      }}>查询原退款结果</button>{canRetryRefund && <button disabled={busy} onClick={() => void perform(true)}>使用原请求恢复退款申请</button>}</div>}
      {order.status === "pending_payment" && Number(order.total_amount) > 0 && <PaymentPanel order={order} />}
      <OrderReviews order={order} refresh={() => query.refetch()} />
      <div className="shop-panel"><h2>售后记录</h2><ShopState pending={refunds.isPending} error={refunds.error} retry={() => void refunds.refetch()} />{refunds.data?.items.map((item) => <p key={item.id}>退款申请：{item.status} · 渠道执行：{item.execution_status} · 资金：{item.funds_status === "confirmed" ? "已确认退回" : item.funds_status === "no_funds" ? "无外部资金" : "尚未确认退回"}</p>)}{refunds.data?.items.length === 0 && <p>暂无售后记录</p>}<div className="shop-pagination"><button disabled={refundPage <= 1 || refunds.isFetching} onClick={() => setRefundPage(refundPage - 1)}>上一页</button><span>第 {refundPage} 页</span><button disabled={!refunds.data || refundPage >= refunds.data.total_pages || refunds.isFetching} onClick={() => setRefundPage(refundPage + 1)}>下一页</button></div></div>
    </>}
  </ShopFrame>;
}
