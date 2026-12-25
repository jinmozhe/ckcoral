import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/AuthForm";
import { fetchRegistrationState, fetchSiteProfile } from "@/lib/api/server";

export const metadata: Metadata = { title: "會員注冊", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

export default async function RegisterPage() {
  const [registrationState, siteProfile] = await Promise.all([fetchRegistrationState(), fetchSiteProfile()]);
  return <AuthForm mode="register" registrationEnabled={registrationState === "enabled"} siteProfile={siteProfile} />;
}
