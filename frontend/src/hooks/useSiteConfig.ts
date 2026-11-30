"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { toast } from "@/components/ui/Toast";
import { extractApiErrorMessage } from "./useGeography";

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

export interface AdminSiteSettings extends PublicSiteConfig {
  goatcounter_site_code: string | null;
  has_goatcounter_api_token: boolean;
  goatcounter_token_hint: string | null;
  has_analytics_password: boolean;
  updated_at: string | null;
}

export interface AdminSiteSettingsUpdatePayload {
  brand_name?: string;
  company_name?: string;
  support_phone?: string;
  support_email?: string;
  whatsapp_support_url?: string | null;
  hero_badge_text?: string;
  hero_title?: string;
  hero_subtitle?: string;
  footer_tagline?: string;
  footer_note?: string;
  analytics_enabled?: boolean;
  goatcounter_site_code?: string | null;
  goatcounter_api_token?: string | null;
  clear_goatcounter_api_token?: boolean;
  analytics_password?: string | null;
}

export interface AnalyticsTopPage {
  path: string;
  title: string;
  count: number;
}

export interface AnalyticsBrowserItem {
  name: string;
  count: number;
}

export interface AnalyticsDailyItem {
  day: string;
  count: number;
}

export interface AnalyticsSummary {
  days: number;
  goatcounter_configured: boolean;
  goatcounter_api_connected: boolean;
  goatcounter_url: string | null;
  goatcounter_error: string | null;
  total_pageviews: number;
  total_visitors: number;
  top_pages: AnalyticsTopPage[];
  browsers: AnalyticsBrowserItem[];
  daily_stats: AnalyticsDailyItem[];
  platform_metrics: {
    total_passengers?: number;
    total_captains?: number;
    approved_captains?: number;
    active_cities?: number;
    total_rides?: number;
    rides_today?: number;
  };
}

export const ANALYTICS_TOKEN_STORAGE_KEY = "reisen_analytics_viewer_token";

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

export function useSiteConfig() {
  return useQuery<PublicSiteConfig>({
    queryKey: ["site-config"],
    queryFn: () => apiClient.get<PublicSiteConfig>("/public/site-config"),
    placeholderData: DEFAULT_SITE_CONFIG,
    staleTime: 60_000,
    retry: 1,
  });
}

export function usePublicServiceCities() {
  return useQuery<PublicServiceCity[]>({
    queryKey: ["public", "service-cities"],
    queryFn: () => apiClient.get<PublicServiceCity[]>("/public/service-cities"),
    staleTime: 15_000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
}

export function useAdminSiteSettings() {
  return useQuery<AdminSiteSettings>({
    queryKey: ["admin-site-settings"],
    queryFn: () => apiClient.get<AdminSiteSettings>("/admin/site-settings"),
  });
}

export function useUpdateAdminSiteSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: AdminSiteSettingsUpdatePayload) =>
      apiClient.put<AdminSiteSettings>("/admin/site-settings", payload),
    onSuccess: (updated) => {
      qc.setQueryData(["admin-site-settings"], updated);
      qc.invalidateQueries({ queryKey: ["site-config"] });
      toast.success("Saved", "Site settings and analytics configuration updated.");
    },
    onError: (err) => {
      toast.error("Save failed", extractApiErrorMessage(err, "Could not update site settings."));
    },
  });
}

export function useUnlockAnalytics() {
  return useMutation({
    mutationFn: (password: string) =>
      apiClient.post<{
        access_token: string;
        token_type: string;
        expires_in_seconds: number;
      }>("/public/analytics/unlock", { password }),
  });
}

export function useAnalyticsSummary(
  days: number,
  viewerToken: string | null,
  enabled: boolean
) {
  return useQuery<AnalyticsSummary>({
    queryKey: ["public-analytics-summary", days, Boolean(viewerToken)],
    enabled,
    queryFn: () =>
      apiClient.get<AnalyticsSummary>(
        "/public/analytics/summary",
        { days },
        viewerToken
          ? {
              headers: { Authorization: `Bearer ${viewerToken}` },
              skipAuthRefresh: true,
            }
          : undefined
      ),
    retry: false,
    staleTime: 30_000,
  });
}
