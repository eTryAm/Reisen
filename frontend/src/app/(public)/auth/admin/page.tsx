import type { Metadata } from "next";
import { AdminAuthClient } from "@/components/auth/AdminAuthClient";

export const metadata: Metadata = {
  title: "Admin Console Sign In",
  robots: { index: false, follow: false },
};

export default function AdminAuthPage() {
  return <AdminAuthClient />;
}
