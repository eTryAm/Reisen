import type { Metadata } from "next";
import { LandingPageClient } from "@/components/public/LandingPageClient";
import {
  DEFAULT_HOMEPAGE_DESCRIPTION,
  DEFAULT_HOMEPAGE_TITLE,
  OG_IMAGE_PATH,
  absoluteUrl,
  buildPublicPageMetadata,
  fetchPublicSeoBootstrapData,
} from "@/lib/seo";

export const revalidate = 300;

export const metadata: Metadata = buildPublicPageMetadata({
  absoluteTitle: DEFAULT_HOMEPAGE_TITLE,
  description: DEFAULT_HOMEPAGE_DESCRIPTION,
  path: "/",
  index: true,
  follow: true,
});

export default async function LandingPage() {
  const { siteConfig, serviceCities } = await fetchPublicSeoBootstrapData();
  const activeCities = serviceCities.filter((c) => c.status === "Active");
  const orgId = absoluteUrl("/#organization");

  const structuredData: Record<string, unknown>[] = [
    {
      "@context": "https://schema.org",
      "@type": "WebSite",
      "@id": absoluteUrl("/#website"),
      name: "REISEN",
      alternateName: "Reisen",
      url: absoluteUrl("/"),
      description: DEFAULT_HOMEPAGE_DESCRIPTION,
      inLanguage: "en-IN",
      publisher: { "@id": orgId },
    },
    {
      "@context": "https://schema.org",
      "@type": "Organization",
      "@id": orgId,
      name: "REISEN",
      url: absoluteUrl("/"),
      logo: {
        "@type": "ImageObject",
        url: absoluteUrl(OG_IMAGE_PATH),
        width: 512,
        height: 512,
      },
      ...(siteConfig
        ? {
            contactPoint: {
              "@type": "ContactPoint",
              contactType: "customer support",
              ...(siteConfig.support_phone
                ? { telephone: siteConfig.support_phone }
                : {}),
              ...(siteConfig.support_email
                ? { email: siteConfig.support_email }
                : {}),
            },
          }
        : {}),
    },
  ];

  if (activeCities.length > 0) {
    structuredData.push({
      "@context": "https://schema.org",
      "@type": "Service",
      name: "REISEN Bike Ride Booking",
      serviceType: "Bike ride-booking platform",
      provider: { "@id": orgId },
      url: absoluteUrl("/"),
      areaServed: activeCities.map((city) => ({
        "@type": "City",
        name: city.name,
      })),
    });
  }

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify(structuredData).replace(/</g, "\\u003c"),
        }}
      />
      <LandingPageClient
        initialSiteConfig={siteConfig}
        initialServiceCities={serviceCities}
      />
    </>
  );
}
