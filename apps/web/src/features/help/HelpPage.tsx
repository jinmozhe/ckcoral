"use client";
import type { ConsumerHelpRead } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { webRequest } from "@/lib/api/http";

export function HelpPage() {
  const query = useQuery({ queryKey: ["help"], queryFn: () => webRequest<ConsumerHelpRead>("/api/v1/system/help") });
  return <ShopFrame title="帮助与支持">
    <section className="shop-panel"><h2>订单与支付</h2><p>付款结果以商城订单状态为准。扫码或唤起微信后，请返回订单查询结果。请求超时请查询原请求，不要重复创建订单。</p><h2>配送与售后</h2><p>平台统一发货，物流单号与虚拟交付信息在订单详情查看。本期支持未发货实物、未交付虚拟商品整单退款，包含原运费；已发货或已交付商品的售后请联系平台核对。</p><h2>账户服务</h2><p>网页使用腾讯云短信验证码登录，与小程序共用已验证手机号对应的账户。历史账户不会自动合并。自助注销尚未开放，请联系平台核对未完结交易与剩余权益。</p></section>
    <section className="shop-panel"><h2>联系平台</h2><ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
      {query.data?.phone && <p>电话：<a href={`tel:${query.data.phone}`}>{query.data.phone}</a></p>}
      {query.data?.email && <p>邮箱：<a href={`mailto:${query.data.email}`}>{query.data.email}</a></p>}
      {query.data && !query.data.phone && !query.data.email && <p>平台尚未配置联系方式。</p>}
      <p>咨询时提供订单号或请求号即可，请勿提供验证码和登录凭据。</p>
    </section>
  </ShopFrame>;
}
