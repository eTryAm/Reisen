import type { Metadata, Viewport } from "next";
import "@/styles/globals.css";
import { ReactQueryProvider } from "@/lib/query-provider";
import { Toaster } from "@/components/ui/Toast";
import { GoatCounterTracker } from "@/components/analytics/GoatCounterTracker";
import { PwaProvider } from "@/components/shared/PwaManager";

export const metadata: Metadata = {
  title: "Reisen – Fast. Reliable. Bike Rides.",
  description:
    "India's bike-only ride-hailing platform. Beat city traffic with fast, safe, and transparent two-wheeler rides.",
  manifest: "/manifest.json",
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: "reisen",
  },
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
          <PwaProvider>
            <GoatCounterTracker />
            {children}
            <Toaster />
          </PwaProvider>
        </ReactQueryProvider>
      </body>
    </html>
  );
}
