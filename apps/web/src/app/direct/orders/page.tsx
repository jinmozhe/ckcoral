import type { Metadata } from "next";
import { DirectOrdersView } from "@/features/direct/DirectOrdersView";
import { fetchSiteProfile } from "@/lib/api/server";

export const metadata: Metadata = { title: "我的直購訂單", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

export default async function DirectOrdersPage() {
  const siteProfile = await fetchSiteProfile();
  return <DirectOrdersView siteProfile={siteProfile} />;
}
