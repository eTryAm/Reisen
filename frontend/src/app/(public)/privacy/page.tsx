import type { Metadata } from "next";
import { PrivacyContent } from "@/components/public/PrivacyContent";
import {
  absoluteUrl,
  buildPublicPageMetadata,
  fetchPublicSeoBootstrapData,
} from "@/lib/seo";

export const revalidate = 3600;

export const metadata: Metadata = buildPublicPageMetadata({
  title: "Privacy Policy",
  description:
    "Read the REISEN Privacy Policy explaining how rider, captain, location, and ride receipt data are securely protected on our bike ride platform.",
  path: "/privacy",
  index: true,
  follow: true,
});

export default async function PrivacyPolicyPage() {
  const { siteConfig } = await fetchPublicSeoBootstrapData();

  const breadcrumbSchema = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [
      {
        "@type": "ListItem",
        position: 1,
        name: "REISEN",
        item: absoluteUrl("/"),
      },
      {
        "@type": "ListItem",
        position: 2,
        name: "Privacy Policy",
        item: absoluteUrl("/privacy"),
      },
    ],
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify(breadcrumbSchema).replace(/</g, "\\u003c"),
        }}
      />
      <PrivacyContent initialSiteConfig={siteConfig} />
    </>
  );
}
