import type { Metadata } from "next";
import { PassengerShell } from "@/components/layouts/PassengerShell";

export const metadata: Metadata = {
  title: {
    default: "Passenger App",
    template: "%s | REISEN",
  },
  robots: { index: false, follow: false },
};

export default function PassengerLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <PassengerShell>{children}</PassengerShell>;
}
