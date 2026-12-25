"use client";

import type { PublicProductRead, PublicProductsApiV1ProductsGetData } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { StoreContent } from "@/features/content";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { shopApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";

type Sort = NonNullable<PublicProductsApiV1ProductsGetData["query"]>["sort"];
function ProductCards({ products }: { products: PublicProductRead[] }) {
  return <div className="product-grid">{products.map((product) => {
    const prices = product.skus.map((sku) => Number(sku.price));
    return <Link className="product-card" key={product.id} href={`/products/${product.id}`}>
      <div className="product-cover">{product.images[0] ? <Image src={product.thumbnail_images?.[0] ?? product.images[0]} alt={product.name} fill sizes="(max-width: 640px) 45vw, 25vw" unoptimized /> : <span>暂无商品图片</span>}</div>
      <h2>{product.name}</h2><p className="product-price">{prices.length ? `¥${Math.min(...prices).toFixed(2)} 起` : "暂无可售规格"}</p>
    </Link>;
  })}</div>;
}

export function CatalogPage({ home = false }: { home?: boolean }) {
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState<Sort>();
  useEffect(() => {
    const selected = new globalThis.URLSearchParams(globalThis.location.search).get("category_id");
    if (selected) setCategory(selected);
  }, []);
  const categories = useQuery({ queryKey: ["categories"], queryFn: shopApi.categories });
  const products = useQuery({ queryKey: ["products", page, search, category, sort], queryFn: () => shopApi.products({ page, page_size: 20, search, category_id: category || undefined, sort }), enabled: !home });
  const recommended = useQuery({ queryKey: ["recommended"], queryFn: shopApi.recommended, enabled: home });
  return <ShopFrame title={home ? "自营精选" : "全部商品"}>
    {home && <StoreContent placement="home" />}
    {home && <div className="shop-intro"><p>日常所需，认真挑选。</p><Link className="primary-action" href="/products">浏览全部商品</Link></div>}
    {!home && <form className="shop-filters" onSubmit={(event) => { event.preventDefault(); setSearch(draft.trim()); setPage(1); }}>
      <input aria-label="搜索商品名称" placeholder="搜索商品名称" maxLength={200} value={draft} onChange={(event) => setDraft(event.target.value)} />
      <button className="primary-action" type="submit">搜索</button>
      <select aria-label="商品分类" value={category} onChange={(event) => { setCategory(event.target.value); setPage(1); }}><option value="">全部分类</option>{categories.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
      <select aria-label="商品排序" value={sort ?? ""} onChange={(event) => { const value = event.target.value; setSort(value === "price_asc" || value === "price_desc" ? value : undefined); setPage(1); }}><option value="">综合排序</option><option value="price_asc">价格升序</option><option value="price_desc">价格降序</option></select>
    </form>}
    {categories.error && !home && <ShopState pending={false} error={categories.error} retry={() => void categories.refetch()} />}
    <ShopState pending={home ? recommended.isPending : products.isPending} error={home ? recommended.error : products.error} retry={() => void (home ? recommended.refetch() : products.refetch())} />
    {home && recommended.data && <><ProductCards products={recommended.data} />{!recommended.data.length && <p className="shop-panel">暂无推荐商品，您可以浏览全部商品。</p>}</>}
    {!home && products.data && <><p className="muted">共 {products.data.total} 件商品，按可售规格基础售价排序，结算优惠以实时报价为准。</p><ProductCards products={products.data.items} />{!products.data.items.length && <p className="shop-panel">没有找到符合条件的商品。</p>}<div className="shop-pagination"><button disabled={page === 1 || products.isFetching} onClick={() => setPage(page - 1)}>上一页</button><span>第 {page} 页</span><button disabled={page >= products.data.total_pages || products.isFetching} onClick={() => setPage(page + 1)}>下一页</button></div></>}
  </ShopFrame>;
}

export function ProductPage({ id }: { id: string }) {
  const query = useQuery({ queryKey: ["product", id], queryFn: () => shopApi.product(id) });
  const client = useQueryClient();
  const [skuId, setSkuId] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const lock = useRef(false);
  const product = query.data;
  const sku = product?.skus.find((item) => item.id === skuId) ?? (product?.skus.length === 1 ? product.skus[0] : undefined);
  async function add() {
    if (!sku || lock.current) return;
    lock.current = true; setBusy(true); setFeedback("");
    try { await shopApi.addCart({ sku_id: sku.id, quantity }); setFeedback("已加入购物车"); await client.invalidateQueries({ queryKey: ["cart"] }); }
    catch (error) { setFeedback(`${errorMessage(error)}。若结果未确认，请先查看购物车，避免重复添加。`); }
    finally { lock.current = false; setBusy(false); }
  }
  return <ShopFrame title={product?.name ?? "商品详情"}>
    <ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    {product && <>
      <div className="product-detail"><div className="product-gallery">{product.images.map((url, index) => <div className="product-cover" key={url}><Image src={url} alt={`${product.name} ${index + 1}`} fill sizes="(max-width: 640px) 90vw, 45vw" unoptimized /></div>)}</div>
        <div className="shop-panel"><p>{product.product_type === "physical" ? "实物商品 · 平台配送" : "虚拟商品 · 在线交付"}</p><p className="product-price">{sku ? `¥${sku.price}` : "请选择规格"}</p>
          {sku?.image_url && <Image src={sku.image_url} width={240} height={240} alt={Object.values(sku.specifications).join(" / ") || product.name} style={{ objectFit: "contain" }} unoptimized />}
          <label htmlFor="sku">商品规格</label><select id="sku" value={sku?.id ?? ""} disabled={busy} onChange={(event) => setSkuId(event.target.value)}><option value="">请选择</option>{product.skus.map((item) => <option key={item.id} value={item.id}>{Object.values(item.specifications).join(" / ") || "默认规格"} · ¥{item.price}</option>)}</select>
          <label htmlFor="quantity">数量</label><input id="quantity" type="number" min={1} max={999} value={quantity} disabled={busy} onChange={(event) => setQuantity(Number(event.target.value))} />
          <p className="muted">库存和最终优惠由结算时确认。</p>
          <button className="primary-action" disabled={busy || !sku || !Number.isInteger(quantity) || quantity < 1 || quantity > 999} onClick={() => void add()}>加入购物车</button>
          <Link className="secondary-action" href="/cart">查看购物车</Link>
          {feedback && <p role="status">{feedback}</p>}
        </div>
      </div>
      <section className="shop-panel"><h2>商品详情</h2>{product.description_format === "restricted_html_v1" && <div className="product-description" dangerouslySetInnerHTML={{ __html: product.description }} />}{product.detail_images.map((image) => <Image key={image.url} src={image.url} alt={product.name} width={image.width} height={image.height} className="detail-image" unoptimized />)}</section>
    </>}
  </ShopFrame>;
}
