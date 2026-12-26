"use client";
import { useRef, useState } from "react";
import type { ConsumerTradeOrderRead, ProductReviewRead } from "@ckcoral/api-client";
import { errorMessage, webRequest } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";

function ReviewEditor({ item, name, refresh }: { item: ConsumerTradeOrderRead["item_reviews"][number]; name: string; refresh: () => Promise<unknown> }) {
  const [rating, setRating] = useState(5);
  const [text, setText] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  async function submit() {
    if (lock.current || submitted || !item.can_review) return;
    lock.current = true; setBusy(true); setError(""); setSubmitted(true);
    try {
      await webRequest<ProductReviewRead>(`/api/v1/order-items/${item.order_item_id}/review`, { method: "POST", body: JSON.stringify({ rating, content: text }) });
      setConfirm(false);
    } catch (caught) { setError(`${errorMessage(caught)}。请查询原评价结果，勿重复提交。`); }
    finally { await refresh(); lock.current = false; setBusy(false); }
  }
  if (item.review) return <div><h3>{name}</h3><p>{item.review.rating} / 5 星 · {formatDateTime(item.review.published_at)}</p><p>{item.review.content || "未填写文字评价"}</p></div>;
  if (!item.can_review) return null;
  return <div className="shop-panel"><h3>评价：{name}</h3>
    <label>评分<select value={rating} disabled={busy || submitted || confirm} onChange={(event) => setRating(Number(event.target.value))}>{[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>{value} 星</option>)}</select></label>
    <label>评价内容<textarea value={text} disabled={busy || submitted || confirm} maxLength={1000} onChange={(event) => setText(event.target.value)} /></label>
    {!submitted && !confirm && <button onClick={() => setConfirm(true)}>提交评价</button>}
    {confirm && !submitted && <div role="alert"><p>评价会公开展示，每条已交付明细只能评价一次。请确认没有填写手机号、地址等个人信息。</p><button disabled={busy} onClick={() => void submit()}>确定提交</button><button disabled={busy} onClick={() => setConfirm(false)}>取消</button></div>}
    {submitted && <p role="status">已发送评价请求，请查询最新事实确认结果。</p>}
    {error && <p role="alert">{error}</p>}
    <button disabled={busy} onClick={() => void refresh()}>查询评价结果</button>
  </div>;
}

export function OrderReviews({ order, refresh }: { order: ConsumerTradeOrderRead; refresh: () => Promise<unknown> }) {
  return <section className="shop-panel"><h2>商品评价</h2>{order.item_reviews.map((item) => <ReviewEditor key={item.order_item_id} item={item} name={order.items.find((line) => line.id === item.order_item_id)?.product_name ?? "订单商品"} refresh={refresh} />)}{!order.item_reviews.some((item) => item.can_review || item.review) && <p>订单交付后可对本人购买的商品评价。</p>}</section>;
}
