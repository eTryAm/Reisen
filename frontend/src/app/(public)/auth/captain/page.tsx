import type { Metadata } from "next";
import { PortalAuthCard } from "@/components/auth/PortalAuthCard";

export const metadata: Metadata = {
  title: "Captain Partner Sign In",
  description:
    "Sign in or onboard as a verified bike Captain partner with REISEN.",
  robots: { index: false, follow: false },
};

export default function CaptainAuthPage() {
  return <PortalAuthCard role="captain" />;
}
