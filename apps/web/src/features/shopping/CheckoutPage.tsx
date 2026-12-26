"use client";

import type { CheckoutQuote, CheckoutRequest } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { shopApi } from "@/lib/api/commerce";
import { ApiError, errorMessage } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";
import { webAuthApi } from "@/features/auth";
import { isCheckoutIntent, useOperationIntent } from "@/lib/operation-intent";

export function CheckoutPage() {
  const user = useQuery({ queryKey: ["current-user"], queryFn: () => webAuthApi.me() });
  const recovery = useOperationIntent(user.data ? `ckcoral:web:checkout:v1:${user.data.id}` : undefined, isCheckoutIntent);
  const cart = useQuery({ queryKey: ["cart"], queryFn: shopApi.cart });
  const addresses = useQuery({ queryKey: ["addresses"], queryFn: shopApi.addresses });
  const router = useRouter();
  const [address, setAddress] = useState("");
  const [draft, setDraft] = useState<CheckoutRequest>();
  const [quote, setQuote] = useState<CheckoutQuote>();
  const [busy, setBusy] = useState(false);
  const unknown = !!recovery.value;
  const [canRetry, setCanRetry] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const selected = cart.data?.filter((item) => item.selected) ?? [];
  const addressId = address || addresses.data?.find((item) => item.is_default)?.id;
  const physical = selected.some((item) => item.product_type === "physical");
  const valid = selected.length > 0 && selected.every((item) => !item.invalid_reason && item.quantity <= item.available_quantity) && (!physical || !!addressId);
  async function preview() {
    if (lock.current || !valid || unknown || !recovery.ready) return;
    lock.current = true; setBusy(true); setError(""); setQuote(undefined);
    try {
      const intent = await shopApi.checkoutIntent();
      const request = { request_id: intent.request_id, items: selected.map((item) => ({ sku_id: item.sku_id, quantity: item.quantity })), address_id: physical ? addressId : null };
      const result = await shopApi.preview(request);
      setDraft({ ...request, quote_fingerprint: result.fingerprint }); setQuote(result);
    } catch (caught) { setError(errorMessage(caught)); }
    finally { lock.current = false; setBusy(false); }
  }
  async function order(retry = false) {
    const input = retry ? recovery.value : draft;
    if (!input || lock.current || !recovery.ready || (retry ? !canRetry : !quote || unknown)) return;
    lock.current = true; setBusy(true); setError("");
    try {
      recovery.save(input); setCanRetry(false);
      const result = await shopApi.order(input);
      recovery.clear(); router.push(`/orders/${result.id}`);
    } catch (caught) {
      if (caught instanceof ApiError && (caught.code === "CHECKOUT_STALE_QUOTE" || caught.status === 422)) {
        setQuote(undefined); setDraft(undefined);
        try {
          recovery.clear();
          setError(`${errorMessage(caught)}。请重新获取报价。`);
        } catch (storageError) {
          setError(`${errorMessage(storageError)}。原请求记录仍保留，请先核对原订单结果。`);
        }
      } else setError(`${errorMessage(caught)}。请查询原请求结果，避免重复下单。`);
    }
    finally { lock.current = false; setBusy(false); }
  }
  return <ShopFrame title="确认订单">
    <ShopState pending={cart.isPending || addresses.isPending || user.isPending} error={cart.error ?? addresses.error ?? user.error} retry={() => { void cart.refetch(); void addresses.refetch(); void user.refetch(); }} />
    {recovery.error && <p role="alert" className="form-alert">{recovery.error}</p>}
    {error && <p role="alert" className="form-alert">{error}</p>}
    <div className="shop-panel"><h2>收货信息</h2>{physical ? <><select aria-label="收货地址" value={addressId ?? ""} disabled={busy || unknown} onChange={(event) => { setAddress(event.target.value); setQuote(undefined); setDraft(undefined); }}><option value="">请选择地址</option>{addresses.data?.map((item) => <option key={item.id} value={item.id}>{item.receiver_name} · {item.province}{item.city}{item.district}{item.street_address}</option>)}</select><Link href="/addresses">管理收货地址</Link></> : <p>虚拟商品无需收货地址。</p>}</div>
    <div className="shop-panel"><h2>购买商品</h2>{selected.map((item) => <p key={item.id}>{item.product_name} · {Object.values(item.specifications).join(" / ")} × {item.quantity}</p>)}{!selected.length && <p>尚未选择商品，<Link href="/cart">返回购物车</Link>。</p>}</div>
    {!unknown && <button className="secondary-action" disabled={busy || !valid || !recovery.ready} onClick={() => void preview()}>获取最新价格与运费</button>}
    {quote && <div className="shop-panel"><p>商品金额：¥{quote.items_amount}</p><p>运费：¥{quote.freight_amount}</p><p className="product-price">合计 ¥{quote.total_amount}</p><p>报价有效至 {formatDateTime(quote.expires_at)}。</p><button className="primary-action" disabled={busy || unknown || new Date(quote.expires_at).getTime() <= Date.now()} onClick={() => void order()}>确认下单</button></div>}
    {recovery.value && <><p>已有待确认的原订单请求：{recovery.value.request_id}，刷新后可继续找回。</p><button className="primary-action" disabled={busy} onClick={async () => {
      if (!recovery.value) return;
      if (lock.current) return; lock.current = true; setBusy(true);
      try { const found = await shopApi.orderByRequest(recovery.value.request_id); recovery.clear(); router.push(`/orders/${found.id}`); }
      catch (caught) {
        if (caught instanceof ApiError && caught.status === 404 && caught.code === "ORDER_NOT_FOUND") setCanRetry(true);
        setError(`${errorMessage(caught)}。可继续查询，或使用原请求恢复。`);
      }
      finally { lock.current = false; setBusy(false); }
    }}>查询原订单结果</button>{canRetry && <button disabled={busy} onClick={() => void order(true)}>使用原请求恢复下单</button>}</>}
  </ShopFrame>;
}
