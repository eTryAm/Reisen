import type { Metadata, Viewport } from "next";
import "@/styles/globals.css";
import { ReactQueryProvider } from "@/lib/query-provider";
import { Toaster } from "@/components/ui/Toast";
import { GoatCounterTracker } from "@/components/analytics/GoatCounterTracker";

export const metadata: Metadata = {
  title: "Reisen – Fast. Reliable. Bike Rides.",
  description:
    "India's bike-only ride-hailing platform. Beat city traffic with fast, safe, and transparent two-wheeler rides.",
  manifest: "/manifest.json",
};

export const viewport: Viewport = {
  themeColor: "#f97316",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-surface-primary font-sans text-text-primary antialiased">
        <ReactQueryProvider>
          <GoatCounterTracker />
          {children}
          <Toaster />
        </ReactQueryProvider>
      </body>
    </html>
  );
}
