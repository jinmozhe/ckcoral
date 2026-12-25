import type { Metadata } from "next";

import { FeedbackBoardView } from "@/features/engagement/FeedbackBoardView";
import { fetchSiteProfile } from "@/lib/api/server";

export const metadata: Metadata = { title: "交易後會員反饋板 · CK Coral" };
export const dynamic = "force-dynamic";

export default async function FeedbackPage() {
  const siteProfile = await fetchSiteProfile();
  return <FeedbackBoardView siteProfile={siteProfile} />;
}
