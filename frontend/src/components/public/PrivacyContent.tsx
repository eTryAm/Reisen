"use client";

import Link from "next/link";
import { ArrowLeft, Shield } from "lucide-react";
import {
  DEFAULT_SITE_CONFIG,
  type PublicSiteConfig,
  useSiteConfig,
} from "@/hooks/useSiteConfig";

export function PrivacyContent({
  initialSiteConfig,
}: {
  initialSiteConfig?: PublicSiteConfig | null;
}) {
  const { data: siteConfig } = useSiteConfig(initialSiteConfig);
  const cfg = siteConfig ?? initialSiteConfig ?? DEFAULT_SITE_CONFIG;
  const telHref = `tel:${cfg.support_phone.replace(/[^+\d]/g, "")}`;

  return (
    <div className="min-h-screen bg-surface-secondary px-4 py-12">
      <div className="mx-auto max-w-3xl rounded-2xl border border-surface-border bg-white p-8 shadow-sm">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary hover:text-brand-600"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to {cfg.brand_name}
        </Link>

        <div className="mt-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
            <Shield className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Privacy Policy</h1>
            <p className="text-xs text-text-muted">{cfg.company_name}</p>
          </div>
        </div>

        <div className="mt-6 space-y-4 text-sm leading-relaxed text-text-secondary">
          <p>
            Reisen collects only the information needed to authenticate your
            account, coordinate safe bike rides, and support receipts and
            safety features.
          </p>
          <h2 className="text-base font-semibold text-text-primary">
            1. Information We Collect
          </h2>
          <p>
            When you sign in via Google Sign-In or create an account, we store
            your name, email address, optional profile photo, and your 10-digit
            mobile number for passenger-captain ride coordination. During active
            rides, pickup/drop coordinates and live captain GPS location are
            used solely for dispatch and trip tracking.
          </p>
          <h2 className="text-base font-semibold text-text-primary">
            2. How We Use Information
          </h2>
          <p>
            We use account details to maintain your 90-day authenticated session,
            match passengers with nearby verified Captains, issue fare receipts,
            and respond to SOS/support requests. We do not sell personal data to
            third parties.
          </p>
          <h2 className="text-base font-semibold text-text-primary">
            3. Account Deletion &amp; Contact
          </h2>
          <p>
            Passengers may delete their account directly from the Profile page at
            any time. For privacy questions, email{" "}
            <a
              href={`mailto:${cfg.support_email}`}
              className="font-medium text-brand-600 hover:underline"
            >
              {cfg.support_email}
            </a>{" "}
            or call{" "}
            <a
              href={telHref}
              className="font-medium text-brand-600 hover:underline"
            >
              {cfg.support_phone}
            </a>
            .
          </p>
        </div>
      </div>
    </div>
  );
}
