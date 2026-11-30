"use client";

import * as React from "react";
import Link from "next/link";
import {
  BarChart3,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Mail,
  Phone,
  Save,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import {
  useAdminSiteSettings,
  useUpdateAdminSiteSettings,
} from "@/hooks/useSiteConfig";
import { extractApiErrorMessage } from "@/hooks/useGeography";

export default function AdminSiteSettingsPage() {
  const settingsQuery = useAdminSiteSettings();
  const updateMutation = useUpdateAdminSiteSettings();

  const [brandName, setBrandName] = React.useState("reisen");
  const [companyName, setCompanyName] = React.useState("Reisen Mobility Pvt. Ltd.");
  const [supportPhone, setSupportPhone] = React.useState("+91 80 4568 9000");
  const [supportEmail, setSupportEmail] = React.useState("support@reisen.in");
  const [whatsappUrl, setWhatsappUrl] = React.useState("");

  const [heroBadgeText, setHeroBadgeText] = React.useState("");
  const [heroTitle, setHeroTitle] = React.useState("");
  const [heroSubtitle, setHeroSubtitle] = React.useState("");
  const [footerTagline, setFooterTagline] = React.useState("");
  const [footerNote, setFooterNote] = React.useState("");

  const [analyticsEnabled, setAnalyticsEnabled] = React.useState(true);
  const [goatcounterCode, setGoatcounterCode] = React.useState("");
  const [goatcounterToken, setGoatcounterToken] = React.useState("");
  const [clearToken, setClearToken] = React.useState(false);
  const [analyticsPassword, setAnalyticsPassword] = React.useState("");
  const [showGcToken, setShowGcToken] = React.useState(false);
  const [showAnalyticsPw, setShowAnalyticsPw] = React.useState(false);

  React.useEffect(() => {
    const s = settingsQuery.data;
    if (!s) return;
    setBrandName(s.brand_name);
    setCompanyName(s.company_name);
    setSupportPhone(s.support_phone);
    setSupportEmail(s.support_email);
    setWhatsappUrl(s.whatsapp_support_url || "");
    setHeroBadgeText(s.hero_badge_text);
    setHeroTitle(s.hero_title);
    setHeroSubtitle(s.hero_subtitle);
    setFooterTagline(s.footer_tagline);
    setFooterNote(s.footer_note);
    setAnalyticsEnabled(s.analytics_enabled);
    setGoatcounterCode(s.goatcounter_site_code || "");
  }, [settingsQuery.data]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await updateMutation.mutateAsync({
      brand_name: brandName,
      company_name: companyName,
      support_phone: supportPhone,
      support_email: supportEmail,
      whatsapp_support_url: whatsappUrl.trim() || null,
      hero_badge_text: heroBadgeText,
      hero_title: heroTitle,
      hero_subtitle: heroSubtitle,
      footer_tagline: footerTagline,
      footer_note: footerNote,
      analytics_enabled: analyticsEnabled,
      goatcounter_site_code: goatcounterCode.trim() || null,
      clear_goatcounter_api_token: clearToken,
      goatcounter_api_token: goatcounterToken.trim() || undefined,
      analytics_password: analyticsPassword.trim() || undefined,
    });
    setGoatcounterToken("");
    setAnalyticsPassword("");
    setClearToken(false);
  };

  if (settingsQuery.isLoading) {
    return <LoadingSpinner label="Loading platform settings..." />;
  }

  if (settingsQuery.isError) {
    return (
      <Card>
        <CardContent className="py-10 text-center">
          <p className="text-base font-semibold text-red-600">
            Could not load site settings
          </p>
          <p className="mt-1 text-sm text-text-secondary">
            {extractApiErrorMessage(
              settingsQuery.error,
              "Super Admin permissions (admin.manage) are required to manage platform settings."
            )}
          </p>
        </CardContent>
      </Card>
    );
  }

  const current = settingsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Site Branding, Contact &amp; Analytics
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Changes save dynamically to PostgreSQL and update your landing page,
            footer, privacy policy, ride receipts, SOS helplines, and GoatCounter tracking.
          </p>
        </div>

        <Link
          href="/analytics"
          target="_blank"
          className="inline-flex items-center gap-2 rounded-lg border border-brand-200 bg-brand-50 px-4 py-2 text-sm font-semibold text-brand-700 hover:bg-brand-100"
        >
          <BarChart3 className="h-4 w-4" />
          Open Analytics Portal
          <ExternalLink className="h-3.5 w-3.5" />
        </Link>
      </div>

      {/* Live Brand Logo Preview */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Sparkles className="h-4 w-4 text-brand-500" />
            Live Logo Preview
          </CardTitle>
          <CardDescription>
            Saffron orange wordmark rendered across public headers, auth screens, and portals
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="flex items-center justify-between rounded-xl border border-surface-border bg-white p-5">
            <span className="text-xs font-medium text-text-muted">Light Header</span>
            <ReisenLogo brandName={brandName} size="lg" />
          </div>
          <div className="flex items-center justify-between rounded-xl bg-slate-950 p-5">
            <span className="text-xs font-medium text-slate-400">Dark Footer / Sidebar</span>
            <ReisenLogo brandName={brandName} size="lg" darkSurface />
          </div>
        </CardContent>
      </Card>

      <form onSubmit={handleSave} className="space-y-6">
        {/* Support & Contact Details */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Phone className="h-4 w-4 text-brand-500" />
              Dynamic Contact &amp; Brand Details
            </CardTitle>
            <CardDescription>
              Controls footer contacts, privacy policy support contact, SOS safety helpline, and ride receipts.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Brand Name
              </label>
              <Input
                value={brandName}
                onChange={(e) => setBrandName(e.target.value)}
                placeholder="reisen"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Legal / Company Name
              </label>
              <Input
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="Reisen Mobility Pvt. Ltd."
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="flex items-center gap-1.5 text-sm font-medium text-text-primary">
                <Phone className="h-3.5 w-3.5 text-brand-500" />
                Support Phone
              </label>
              <Input
                value={supportPhone}
                onChange={(e) => setSupportPhone(e.target.value)}
                placeholder="+91 80 4568 9000"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="flex items-center gap-1.5 text-sm font-medium text-text-primary">
                <Mail className="h-3.5 w-3.5 text-brand-500" />
                Support Email
              </label>
              <Input
                type="email"
                value={supportEmail}
                onChange={(e) => setSupportEmail(e.target.value)}
                placeholder="support@reisen.in"
                required
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label className="block text-sm font-medium text-text-primary">
                WhatsApp Support URL (Optional)
              </label>
              <Input
                value={whatsappUrl}
                onChange={(e) => setWhatsappUrl(e.target.value)}
                placeholder="https://wa.me/919876543210"
              />
              <p className="text-xs text-text-muted">
                Leave empty to hide WhatsApp link from footer, or enter full https:// link.
              </p>
            </div>
          </CardContent>
        </Card>

        {/* Editable Landing & Footer Materials */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Globe className="h-4 w-4 text-brand-500" />
              Landing Page &amp; Footer Copy
            </CardTitle>
            <CardDescription>
              Edit headline messaging and footer text displayed to visitors on the home page.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Hero Badge Text
              </label>
              <Input
                value={heroBadgeText}
                onChange={(e) => setHeroBadgeText(e.target.value)}
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Hero Title Prefix
              </label>
              <Input
                value={heroTitle}
                onChange={(e) => setHeroTitle(e.target.value)}
                required
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label className="block text-sm font-medium text-text-primary">
                Hero Subtitle
              </label>
              <textarea
                rows={3}
                value={heroSubtitle}
                onChange={(e) => setHeroSubtitle(e.target.value)}
                required
                className="w-full rounded-lg border border-surface-border bg-white px-3 py-2 text-sm text-text-primary focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Footer Tagline
              </label>
              <Input
                value={footerTagline}
                onChange={(e) => setFooterTagline(e.target.value)}
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Footer Note
              </label>
              <Input
                value={footerNote}
                onChange={(e) => setFooterNote(e.target.value)}
                required
              />
            </div>
          </CardContent>
        </Card>

        {/* GoatCounter & Footer Analytics Password */}
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <BarChart3 className="h-4 w-4 text-brand-500" />
                  GoatCounter Analytics &amp; Portal Password
                </CardTitle>
                <CardDescription>
                  Connect your GoatCounter account for live traffic charts at /analytics (linked in the footer).
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                {current?.goatcounter_url ? (
                  <Badge variant="success">Code Set</Badge>
                ) : (
                  <Badge variant="warning">Code Needed</Badge>
                )}
                {current?.has_goatcounter_api_token && (
                  <Badge variant="info">API Token {current.goatcounter_token_hint}</Badge>
                )}
                {current?.has_analytics_password ? (
                  <Badge variant="success">Password Set</Badge>
                ) : (
                  <Badge variant="warning">No Password Set</Badge>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <label className="flex items-center gap-2.5 text-sm font-medium text-text-primary">
              <input
                type="checkbox"
                checked={analyticsEnabled}
                onChange={(e) => setAnalyticsEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-surface-border text-brand-500 focus:ring-brand-500"
              />
              Enable GoatCounter visitor script across all pages
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  GoatCounter Site Code or Domain
                </label>
                <Input
                  value={goatcounterCode}
                  onChange={(e) => setGoatcounterCode(e.target.value)}
                  placeholder="reisen (for https://reisen.goatcounter.com)"
                />
                <p className="text-xs text-text-muted">
                  Your GoatCounter subdomain code (e.g. <code>reisen</code>) or custom analytics domain.
                </p>
              </div>

              <div className="space-y-1.5">
                <label className="flex items-center gap-1.5 text-sm font-medium text-text-primary">
                  <KeyRound className="h-3.5 w-3.5 text-brand-500" />
                  GoatCounter API Token (Stats Read)
                </label>
                <div className="relative">
                  <Input
                    type={showGcToken ? "text" : "password"}
                    value={goatcounterToken}
                    onChange={(e) => setGoatcounterToken(e.target.value)}
                    placeholder={
                      current?.has_goatcounter_api_token
                        ? `Leave blank to keep (${current.goatcounter_token_hint})`
                        : "Paste GoatCounter API token"
                    }
                    className="pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowGcToken((p) => !p)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary"
                    aria-label="Toggle API token visibility"
                  >
                    {showGcToken ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {current?.has_goatcounter_api_token && (
                  <label className="flex items-center gap-2 pt-1 text-xs text-text-secondary">
                    <input
                      type="checkbox"
                      checked={clearToken}
                      onChange={(e) => setClearToken(e.target.checked)}
                    />
                    Remove stored API token on save
                  </label>
                )}
              </div>

              <div className="space-y-1.5 sm:col-span-2">
                <label className="block text-sm font-medium text-text-primary">
                  Site Analytics Login Password (for Footer → /analytics)
                </label>
                <div className="relative max-w-md">
                  <Input
                    type={showAnalyticsPw ? "text" : "password"}
                    value={analyticsPassword}
                    onChange={(e) => setAnalyticsPassword(e.target.value)}
                    placeholder={
                      current?.has_analytics_password
                        ? "Enter a new password (min 6 chars) to rotate"
                        : "Set a strong password (min 6 chars)"
                    }
                    minLength={6}
                    className="pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowAnalyticsPw((p) => !p)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary"
                    aria-label="Toggle analytics password visibility"
                  >
                    {showAnalyticsPw ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
                <p className="text-xs text-text-muted">
                  Stored securely using bcrypt on the server. Leave blank to keep the existing password.
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-surface-border bg-surface-secondary p-4 text-xs text-text-secondary">
              <p className="font-semibold text-text-primary">
                Keys needed from GoatCounter:
              </p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                <li>
                  <strong>Site Code</strong>: From your GoatCounter URL{" "}
                  <code>https://&lt;your-code&gt;.goatcounter.com</code> (stored in{" "}
                  <code>GOATCOUNTER_SITE_CODE</code> or saved above).
                </li>
                <li>
                  <strong>API Token</strong>: In GoatCounter →{" "}
                  <em>User settings → API tokens → Add new</em> with{" "}
                  <strong>Access to Stats (read)</strong> permission. Enables charts inside{" "}
                  <code>/analytics</code> without leaving your site.
                </li>
                <li>
                  <strong>Analytics Password</strong>: Protects the public footer{" "}
                  <code>/analytics</code> portal from unauthorized viewers.
                </li>
              </ul>
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <Button type="submit" size="lg" isLoading={updateMutation.isPending}>
            <Save className="h-4 w-4" />
            Save All Settings
          </Button>
        </div>
      </form>
    </div>
  );
}
