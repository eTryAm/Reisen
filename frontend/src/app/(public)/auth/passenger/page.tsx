import type { Metadata } from "next";
import { PortalAuthCard } from "@/components/auth/PortalAuthCard";

export const metadata: Metadata = {
  title: "Passenger Sign In",
  description:
    "Sign in or create a REISEN passenger account to book convenient two-wheeler bike rides.",
  robots: { index: false, follow: false },
};

export default function PassengerAuthPage() {
  return <PortalAuthCard role="passenger" />;
}
