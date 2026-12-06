import type { Metadata } from "next";
import type { PublicServiceCity, PublicSiteConfig } from "./site-config-defaults";

export const PRODUCTION_SITE_URL = "https://reisen.youthempowerment.in";

export const DEFAULT_HOMEPAGE_TITLE =
  "REISEN – Book Affordable Bike Rides | Convenient Local Travel";
export const DEFAULT_HOMEPAGE_DESCRIPTION =
  "Book convenient and affordable bike rides with REISEN. Find available rides, connect with a captain and make your local journeys easier.";

export const OG_IMAGE_PATH = "/icons/icon-512.png";

/**
 * Always resolves canonical URLs to the verified production hostname so localhost
 * or staging/preview deployments never leak into canonicals or sitemap entries.
 */
export function getProductionSiteUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_SITE_URL || "").trim().replace(/\/+$/, "");
  if (
    configured &&
    configured.startsWith("https://") &&
    !configured.includes("localhost") &&
    !configured.includes("127.0.0.1") &&
    !configured.endsWith(".vercel.app") &&
    !configured.endsWith(".onrender.com")
  ) {
    return configured;
  }
  return PRODUCTION_SITE_URL;
}

export function absoluteUrl(path = "/"): string {
  const base = getProductionSiteUrl();
  if (!path || path === "/") return `${base}/`;
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${base}${normalized}`;
}

export function buildPublicPageMetadata({
  title,
  absoluteTitle,
  description,
  path,
  index = true,
  follow = true,
}: {
  title?: string;
  absoluteTitle?: string;
  description: string;
  path: string;
  index?: boolean;
  follow?: boolean;
}): Metadata {
  const canonicalUrl = absoluteUrl(path);
  const fullTitle = absoluteTitle || (title ? `${title} | REISEN` : DEFAULT_HOMEPAGE_TITLE);

  return {
    title: absoluteTitle ? { absolute: absoluteTitle } : title,
    description,
    alternates: {
      canonical: path === "/" ? "/" : path,
    },
    robots: {
      index,
      follow,
      googleBot: {
        index,
        follow,
        ...(index
          ? {
              "max-image-preview": "large",
              "max-snippet": -1,
              "max-video-preview": -1,
            }
          : {}),
      },
    },
    openGraph: {
      type: "website",
      locale: "en_IN",
      siteName: "REISEN",
      title: fullTitle,
      description,
      url: canonicalUrl,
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
      title: fullTitle,
      description,
      images: [OG_IMAGE_PATH],
    },
  };
}

/**
 * Safely fetches public dynamic site configuration and verified active operating cities
 * during SSR/ISR so crawlers see real operational availability without hardcoding.
 */
export async function fetchPublicSeoBootstrapData(): Promise<{
  siteConfig: PublicSiteConfig | null;
  serviceCities: PublicServiceCity[];
}> {
  const rawBase = (
    process.env.INTERNAL_API_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    ""
  )
    .trim()
    .replace(/\/+$/, "");

  if (
    !rawBase ||
    rawBase.includes("localhost") ||
    rawBase.includes("127.0.0.1")
  ) {
    return { siteConfig: null, serviceCities: [] };
  }

  const fetchJson = async <T,>(endpoint: string): Promise<T | null> => {
    try {
      const res = await fetch(`${rawBase}/api/v1${endpoint}`, {
        next: { revalidate: 300 },
        signal: AbortSignal.timeout(2500),
      });
      if (!res.ok) return null;
      return (await res.json()) as T;
    } catch {
      return null;
    }
  };

  const [siteConfig, serviceCities] = await Promise.all([
    fetchJson<PublicSiteConfig>("/public/site-config"),
    fetchJson<PublicServiceCity[]>("/public/service-cities"),
  ]);

  return {
    siteConfig,
    serviceCities: Array.isArray(serviceCities) ? serviceCities : [],
  };
}
