import type { Metadata } from "next";
import { ProviderShell } from "@/components/layouts/ProviderShell";

export const metadata: Metadata = {
  title: "Car Rental Partner Portal",
  robots: { index: false, follow: false },
};

export default function ProviderLayout({ children }: { children: React.ReactNode }) {
  return <ProviderShell>{children}</ProviderShell>;
}
