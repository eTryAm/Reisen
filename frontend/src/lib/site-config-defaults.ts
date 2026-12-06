export interface PublicSiteConfig {
  brand_name: string;
  company_name: string;
  support_phone: string;
  support_email: string;
  whatsapp_support_url: string | null;
  hero_badge_text: string;
  hero_title: string;
  hero_subtitle: string;
  footer_tagline: string;
  footer_note: string;
  analytics_enabled: boolean;
  goatcounter_url: string | null;
  analytics_password_configured: boolean;
}

export interface PublicServiceCity {
  id: string;
  name: string;
  state: string;
  slug: string;
  status: "Active" | "Coming Soon";
  is_active: boolean;
  is_operationally_authorized: boolean;
  operating_hours_start: string | null;
  operating_hours_end: string | null;
  active_areas: string[];
  active_zones_count: number;
}

export const DEFAULT_SITE_CONFIG: PublicSiteConfig = {
  brand_name: "reisen",
  company_name: "Reisen Mobility Pvt. Ltd.",
  support_phone: "+91 80 4568 9000",
  support_email: "support@reisen.in",
  whatsapp_support_url: null,
  hero_badge_text: "India's Bike-Only Ride Platform",
  hero_title: "Your City. Your Ride.",
  hero_subtitle:
    "Skip gridlock and cut your daily commute in half. Affordable, helmet-safe bike rides across Indian cities — ready in minutes at your doorstep.",
  footer_tagline:
    "Fast, reliable, and safe bike-only ride hailing built for Indian cities.",
  footer_note: "Bike-Only Urban Mobility • India",
  analytics_enabled: true,
  goatcounter_url: null,
  analytics_password_configured: false,
};
