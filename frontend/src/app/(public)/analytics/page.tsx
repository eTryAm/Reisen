import type { Metadata } from "next";
import { SiteAnalyticsClient } from "@/components/analytics/SiteAnalyticsClient";

export const metadata: Metadata = {
  title: "Site Analytics",
  robots: { index: false, follow: false },
};

export default function SiteAnalyticsPage() {
  return <SiteAnalyticsClient />;
}
