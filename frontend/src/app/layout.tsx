import type { Metadata, Viewport } from "next";
import "@/styles/globals.css";
import { ReactQueryProvider } from "@/lib/query-provider";
import { Toaster } from "@/components/ui/Toast";
import { GoatCounterTracker } from "@/components/analytics/GoatCounterTracker";
import { PwaProvider } from "@/components/shared/PwaManager";
import {
  DEFAULT_HOMEPAGE_DESCRIPTION,
  DEFAULT_HOMEPAGE_TITLE,
  OG_IMAGE_PATH,
  getProductionSiteUrl,
} from "@/lib/seo";

const googleVerificationToken = (
  process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION || ""
).trim();

export const metadata: Metadata = {
  metadataBase: new URL(getProductionSiteUrl()),
  applicationName: "REISEN",
  title: {
    default: DEFAULT_HOMEPAGE_TITLE,
    template: "%s | REISEN",
  },
  description: DEFAULT_HOMEPAGE_DESCRIPTION,
  keywords: [
    "REISEN",
    "REISEN bike rides",
    "bike ride booking",
    "bike taxi booking",
    "affordable bike rides",
    "local bike transportation",
  ],
  formatDetection: {
    telephone: false,
  },
  openGraph: {
    type: "website",
    locale: "en_IN",
    siteName: "REISEN",
    title: DEFAULT_HOMEPAGE_TITLE,
    description: DEFAULT_HOMEPAGE_DESCRIPTION,
    url: "/",
    images: [
      {
        url: OG_IMAGE_PATH,
        width: 512,
        height: 512,
        alt: "REISEN — Bike Ride-Booking Platform",
      },
    ],
  },
  twitter: {
    card: "summary",
    title: DEFAULT_HOMEPAGE_TITLE,
    description: DEFAULT_HOMEPAGE_DESCRIPTION,
    images: [OG_IMAGE_PATH],
  },
  ...(googleVerificationToken
    ? { verification: { google: googleVerificationToken } }
    : {}),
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
  width: "device-width",
  initialScale: 1,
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
