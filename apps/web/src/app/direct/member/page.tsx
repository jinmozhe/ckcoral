import type { Metadata } from "next";

import { DirectMemberView } from "@/features/engagement/DirectMemberView";
import { fetchSiteProfile } from "@/lib/api/server";

export const metadata: Metadata = { title: "會員直購中心 · CK Coral" };
export const dynamic = "force-dynamic";

export default async function DirectMemberPage() {
  const siteProfile = await fetchSiteProfile();
  return <DirectMemberView siteProfile={siteProfile} />;
}
