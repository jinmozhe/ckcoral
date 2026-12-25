"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ShoppingBag, ShoppingCart, UserRound } from "lucide-react";
import { errorMessage } from "@/lib/api/http";

export function ShopFrame({ title, children }: { title: string; children: ReactNode }) {
  return <main>
    <header className="shop-header"><Link href="/" className="wordmark"><ShoppingBag size={22} /> ckcoral</Link>
      <nav aria-label="商城导航"><Link href="/products">全部商品</Link><Link href="/cart"><ShoppingCart size={18} />购物车</Link><Link href="/orders">我的订单</Link><Link href="/account"><UserRound size={18} />我的</Link></nav>
    </header>
    <section className="shop-container"><h1>{title}</h1>{children}</section>
    <footer className="shop-footer">平台自营 · 统一发货 · <Link href="/help">帮助与售后服务</Link></footer>
  </main>;
}

export function ShopState({ pending, error, retry }: { pending: boolean; error: unknown; retry: () => void }) {
  if (pending) return <p role="status" className="shop-panel">正在加载，请稍候</p>;
  if (error) return <div role="alert" className="form-alert">{errorMessage(error)}<button className="secondary-action" onClick={retry}>重试</button></div>;
  return null;
}
