import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/AuthForm";
import { fetchSiteProfile } from "@/lib/api/server";

export const metadata: Metadata = { title: "找回密碼", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

export default async function ForgotPasswordPage() {
  const siteProfile = await fetchSiteProfile();
  return <AuthForm mode="reset" siteProfile={siteProfile} />;
}
