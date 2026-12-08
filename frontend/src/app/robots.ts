import type { MetadataRoute } from "next";
import { absoluteUrl, getProductionSiteUrl } from "@/lib/seo";

export default function robots(): MetadataRoute.Robots {
  const siteUrl = getProductionSiteUrl();

  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/cars", "/privacy", "/terms", "/_next/static/", "/icons/", "/icon.svg"],
        disallow: [
          "/admin",
          "/auth/admin",
          "/provider",
          "/auth/provider",
          "/rentals",
          "/analytics",
          "/api/v1/admin/",
          "/api/v1/provider/",
          "/api/v1/auth/",
          "/api/v1/financial/",
        ],
      },
    ],
    sitemap: absoluteUrl("/sitemap.xml"),
    host: siteUrl,
  };
}
