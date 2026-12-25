"use client";

import type { PublicAdCategoryRead, PublicAdRead, PublicContentBlockRead } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { ShopState } from "@/components/ShopFrame";
import { webRequest } from "@/lib/api/http";
import { contentHref } from "@/lib/content-navigation";

function adHref(ad: PublicAdRead) {
  if (ad.link_type === "product" && ad.target_product_id) return `/products/${ad.target_product_id}`;
  if (ad.link_type === "category" && ad.target_category_id) return `/products?category_id=${ad.target_category_id}`;
  return ad.link_type === "miniapp_page" && ad.link_value ? contentHref(ad.link_value) : undefined;
}

export function StoreContent({ placement }: { placement: "home" | "mine" }) {
  const [notice, setNotice] = useState("");
  const ads = useQuery({ queryKey: ["content", "ads", placement], queryFn: () => webRequest<PublicAdCategoryRead>(`/api/v1/ads/categories/${placement}`) });
  const block = useQuery({ queryKey: ["content", "block", placement], queryFn: () => webRequest<PublicContentBlockRead>(`/api/v1/blocks/${placement}_notice`) });
  return <>
    <ShopState pending={ads.isPending || block.isPending} error={ads.error ?? block.error} retry={() => { void ads.refetch(); void block.refetch(); }} />
    {!!ads.data?.items?.length && <section aria-label={ads.data.name} className={`store-ads store-ads-${ads.data.layout_type}`}>
      {ads.data.items.map((ad) => {
        const href = adHref(ad);
        const body = <><Image src={ad.image_url} alt={ad.title} width={ad.image_width ?? 1200} height={ad.image_height ?? 480} style={{ width: "100%", height: "auto" }} unoptimized /><span>{ad.subtitle}</span></>;
        return href ? <Link key={ad.id} href={href}>{body}</Link> : <div key={ad.id}>{body}{ad.link_type === "miniapp_page" && <p>此活动详情请在小程序查看。</p>}</div>;
      })}
    </section>}
    {block.data?.exists && <section className="shop-panel content-block" aria-label="商城公告" onClick={(event) => {
      const target = event.target;
      if (!(target instanceof globalThis.Element)) return;
      const anchor = target.closest("a");
      if (!anchor) return;
      event.preventDefault();
      const href = contentHref(anchor.getAttribute("href") ?? "");
      if (href) globalThis.location.assign(href);
      else setNotice("此内容指向小程序专属页面，请在小程序查看。");
    }} dangerouslySetInnerHTML={{ __html: block.data.content_html ?? "" }} />}
    {notice && <p role="status">{notice}</p>}
  </>;
}
