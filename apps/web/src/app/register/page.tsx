import type { Metadata } from "next";
import { redirect } from "next/navigation";

export const metadata: Metadata = { title: "注册", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

export default function RegisterPage() {
  redirect("/login");
}
