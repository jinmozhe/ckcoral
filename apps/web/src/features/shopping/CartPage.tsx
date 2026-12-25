"use client";

import type { ConsumerCartItemRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { shopApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";

export function CartPage() {
  const query = useQuery({ queryKey: ["cart"], queryFn: shopApi.cart });
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [remove, setRemove] = useState<ConsumerCartItemRead>();
  const lock = useRef(false);
  async function update(operation: () => Promise<unknown>) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError("");
    try { await operation(); setRemove(undefined); await client.invalidateQueries({ queryKey: ["cart"] }); }
    catch (caught) { setError(`${errorMessage(caught)}。请刷新核对购物车后再操作。`); }
    finally { lock.current = false; setBusy(false); }
  }
  const selected = query.data?.filter((item) => item.selected) ?? [];
  const valid = selected.length > 0 && selected.every((item) => !item.invalid_reason && item.available_quantity >= item.quantity);
  return <ShopFrame title="购物车">
    <ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    {error && <p role="alert" className="form-alert">{error}</p>}
    {query.data?.map((item) => <div className="shop-panel shop-row" key={item.id}>
      <label><input aria-label={`选择 ${item.product_name}`} type="checkbox" checked={item.selected} disabled={busy} onChange={(event) => void update(() => shopApi.updateCart(item.id, { revision: item.revision, selected: event.target.checked }))} /></label>
      <div className="shop-grow"><Link href={item.product_id ? `/products/${item.product_id}` : "/products"}>{item.product_name}</Link><p>{Object.values(item.specifications).join(" / ")}</p>{item.invalid_reason && <p role="alert">{item.invalid_reason}</p>}<p>{item.unit_price == null ? "价格不可用" : `¥${item.unit_price}`}</p></div>
      <div className="quantity-control"><button aria-label="减少数量" disabled={busy || item.quantity <= 1} onClick={() => void update(() => shopApi.updateCart(item.id, { revision: item.revision, quantity: item.quantity - 1 }))}>−</button><span>{item.quantity}</span><button aria-label="增加数量" disabled={busy || item.quantity >= Math.min(999, item.available_quantity)} onClick={() => void update(() => shopApi.updateCart(item.id, { revision: item.revision, quantity: item.quantity + 1 }))}>+</button></div>
      <button disabled={busy} onClick={() => setRemove(item)}>移除</button>
    </div>)}
    {query.data?.length === 0 && <div className="shop-panel">购物车还是空的。<Link href="/products">去选购商品</Link></div>}
    {remove && <div role="alert" className="form-alert">确定移除“{remove.product_name}”？<button disabled={busy} onClick={() => void update(() => shopApi.removeCart(remove.id))}>确定</button><button disabled={busy} onClick={() => setRemove(undefined)}>取消</button></div>}
    <div className="shop-row"><p>已选择 {selected.length} 种商品，最终价格与运费以结算报价为准。</p>{valid && !busy ? <Link className="primary-action" href="/checkout">去结算</Link> : <button className="primary-action" disabled>请选择可购买商品</button>}</div>
  </ShopFrame>;
}
