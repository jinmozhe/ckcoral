import type { Metadata } from "next";
import { DirectShopView } from "@/features/direct/DirectShopView";
import { fetchSiteProfile } from "@/lib/api/server";

export const metadata: Metadata = { title: "CK Coral 會員直購商城" };
export const dynamic = "force-dynamic";

export default async function DirectShopPage() {
  const siteProfile = await fetchSiteProfile();
  return <DirectShopView siteProfile={siteProfile} />;
}
