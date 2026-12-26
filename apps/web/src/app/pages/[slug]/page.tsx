import type { Metadata } from "next";
import Link from "next/link";

import { SiteBrand } from "@/features/site";
import { fetchContentPage, fetchSiteProfile } from "@/lib/api/server";
import { WEB_DEFAULT_TIME_ZONE, formatDateTime } from "@/lib/datetime";

export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const result = await fetchContentPage(slug);
  if (result.status === "ok") {
    return { title: result.page.title };
  }
  return { title: "內容單頁" };
}

export default async function ContentPageView({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const [result, siteProfile] = await Promise.all([fetchContentPage(slug), fetchSiteProfile()]);

  return (
    <main className="account-shell">
      <header className="home-header">
        <SiteBrand profile={siteProfile} />
        <nav>
          <Link href="/">返回商城</Link> · <Link href="/login">會員登錄</Link> · <Link href="/register">會員注冊</Link>
        </nav>
      </header>
      <section className="shop-container">
        {result.status === "not_found" && (
          <div className="shop-panel">
            <h1>頁面不存在</h1>
            <p>您訪問的內容單頁（{slug}）不存在或已停用。</p>
            <p>
              <Link href="/">返回首頁</Link>
            </p>
          </div>
        )}
        {result.status === "unavailable" && (
          <div className="shop-panel" role="alert">
            <h1>服務暫時不可用</h1>
            <p>未能載入內容單頁，請稍後刷新重試。</p>
          </div>
        )}
        {result.status === "ok" && (
          <article className="shop-panel">
            <h1>{result.page.title}</h1>
            <p className="field-hint">
              版本：v{result.page.version} · 更新時間：{formatDateTime(result.page.updated_at, { timeZone: WEB_DEFAULT_TIME_ZONE })}
            </p>
            <div dangerouslySetInnerHTML={{ __html: result.page.content_html }} />
          </article>
        )}
      </section>
    </main>
  );
}
