import type { Metadata } from "next";
import { AdminShell } from "@/components/layouts/AdminShell";

export const metadata: Metadata = {
  title: {
    default: "Admin Console",
    template: "%s | REISEN Admin",
  },
  robots: { index: false, follow: false },
};

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AdminShell>{children}</AdminShell>;
}
