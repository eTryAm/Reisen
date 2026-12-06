import type { Metadata } from "next";
import { CaptainShell } from "@/components/layouts/CaptainShell";

export const metadata: Metadata = {
  title: {
    default: "Captain Portal",
    template: "%s | REISEN Captain",
  },
  robots: { index: false, follow: false },
};

export default function CaptainLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <CaptainShell>{children}</CaptainShell>;
}
