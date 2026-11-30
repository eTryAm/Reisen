"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  ArrowLeft,
  BarChart3,
  Bike,
  Building2,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  Lock,
  LogOut,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import {
  ANALYTICS_TOKEN_STORAGE_KEY,
  DEFAULT_SITE_CONFIG,
  useAnalyticsSummary,
  useSiteConfig,
  useUnlockAnalytics,
} from "@/hooks/useSiteConfig";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useAuthStore } from "@/store/authStore";

export default function SiteAnalyticsPage() {
  const { data: siteConfig } = useSiteConfig();
  const cfg = siteConfig ?? DEFAULT_SITE_CONFIG;
  const { userType, checkAuth } = useAuthStore();

  const [mounted, setMounted] = React.useState(false);
  const [viewerToken, setViewerToken] = React.useState<string | null>(null);
  const [days, setDays] = React.useState<number>(30);
  const [password, setPassword] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [unlockError, setUnlockError] = React.useState("");

  const unlockMutation = useUnlockAnalytics();

  React.useEffect(() => {
    setMounted(true);
    try {
      const saved = sessionStorage.getItem(ANALYTICS_TOKEN_STORAGE_KEY);
      if (saved) {
        setViewerToken(saved);
      }
    } catch {
      // Ignore storage failures in restricted browsing modes
    }
  }, []);

  const isAdminSession = mounted && checkAuth() && userType === "admin";
  const hasAccess = isAdminSession || Boolean(viewerToken);

  const summaryQuery = useAnalyticsSummary(days, isAdminSession ? null : viewerToken, hasAccess);

  React.useEffect(() => {
    if (summaryQuery.isError && viewerToken && !isAdminSession) {
      try {
        sessionStorage.removeItem(ANALYTICS_TOKEN_STORAGE_KEY);
      } catch {
        // Ignore
      }
      setViewerToken(null);
      setUnlockError("Session expired or password changed. Please enter the analytics password again.");
    }
  }, [summaryQuery.isError, viewerToken, isAdminSession]);

  const handleUnlock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!password.trim()) {
      setUnlockError("Enter the analytics password.");
      return;
    }
    setUnlockError("");
    try {
      const res = await unlockMutation.mutateAsync(password);
      try {
        sessionStorage.setItem(ANALYTICS_TOKEN_STORAGE_KEY, res.access_token);
      } catch {
        // Ignore storage errors
      }
      setViewerToken(res.access_token);
      setPassword("");
    } catch (err) {
      setUnlockError(extractApiErrorMessage(err, "Invalid analytics password."));
    }
  };

  const handleLock = () => {
    try {
      sessionStorage.removeItem(ANALYTICS_TOKEN_STORAGE_KEY);
    } catch {
      // Ignore
    }
    setViewerToken(null);
    setPassword("");
    setUnlockError("");
  };

  if (!mounted) {
    return <LoadingSpinner overlay label="Loading Site Analytics..." />;
  }

  if (!hasAccess) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950 px-4 py-12 text-slate-100">
        <div className="mb-6 w-full max-w-md">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-brand-400"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to {cfg.brand_name}
          </Link>
        </div>

        <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-2xl">
          <div className="mb-6 flex flex-col items-center text-center">
            <ReisenLogo brandName={cfg.brand_name} size="lg" badge="Analytics" darkSurface className="mb-4" />
            <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-brand-500/15 text-brand-400 ring-1 ring-brand-500/30">
              <Lock className="h-5 w-5" />
            </div>
            <h1 className="text-xl font-bold text-white">Protected Traffic Analytics</h1>
            <p className="mt-1 text-sm text-slate-400">
              Enter your site analytics password to view visitor stats powered by GoatCounter.
            </p>
          </div>

          <form onSubmit={handleUnlock} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-300">
                Analytics Password
              </label>
              <div className="relative">
                <Input
                  type={showPassword ? "text" : "password"}
                  placeholder="Enter analytics password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (unlockError) setUnlockError("");
                  }}
                  autoComplete="current-password"
                  className="border-slate-700 bg-slate-800 pr-10 text-white placeholder:text-slate-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {unlockError && (
              <div className="rounded-lg border border-red-800/70 bg-red-950/60 px-3 py-2 text-xs text-red-300">
                {unlockError}
              </div>
            )}

            {!cfg.analytics_password_configured && (
              <div className="rounded-lg border border-amber-700/50 bg-amber-950/40 px-3 py-2.5 text-xs text-amber-200">
                An analytics password has not been set yet. Sign in to the{" "}
                <Link href="/admin/settings" className="font-semibold text-brand-400 underline">
                  Admin Console → Site &amp; Analytics
                </Link>{" "}
                to configure it.
              </div>
            )}

            <Button type="submit" size="lg" className="w-full" isLoading={unlockMutation.isPending}>
              Unlock Site Analytics
            </Button>
          </form>

          <div className="mt-6 border-t border-slate-800 pt-4 text-center text-xs text-slate-500">
            Super Admin?{" "}
            <Link href="/auth/admin" className="font-medium text-brand-400 hover:text-brand-300">
              Sign in via Admin Console
            </Link>{" "}
            to open analytics directly.
          </div>
        </div>
      </div>
    );
  }

  const data = summaryQuery.data;
  const maxDaily = Math.max(1, ...(data?.daily_stats || []).map((d) => d.count));
  const maxPageCount = Math.max(1, ...(data?.top_pages || []).map((p) => p.count));
  const totalBrowsers = Math.max(1, (data?.browsers || []).reduce((acc, b) => acc + b.count, 0));

  return (
    <div className="min-h-screen bg-surface-secondary">
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950 text-white">
        <div className="page-container flex flex-wrap items-center justify-between gap-4 py-3.5">
          <div className="flex items-center gap-4">
            <Link href="/">
              <ReisenLogo brandName={cfg.brand_name} size="sm" badge="Analytics" darkSurface />
            </Link>
            <div className="hidden text-xs text-slate-400 sm:block">
              GoatCounter Web Traffic &amp; Platform Insights
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-lg border border-slate-800 bg-slate-900 p-0.5 text-xs">
              {[7, 14, 30, 90].map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setDays(d)}
                  className={
                    days === d
                      ? "rounded-md bg-brand-500 px-2.5 py-1 font-semibold text-white"
                      : "rounded-md px-2.5 py-1 text-slate-300 hover:text-white"
                  }
                >
                  {d}d
                </button>
              ))}
            </div>

            <Button
              variant="outline"
              size="sm"
              className="border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
              onClick={() => summaryQuery.refetch()}
              disabled={summaryQuery.isFetching}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${summaryQuery.isFetching ? "animate-spin" : ""}`} />
              Refresh
            </Button>

            {data?.goatcounter_url && (
              <a
                href={data.goatcounter_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-brand-500/40 bg-brand-500/15 px-3 py-1.5 text-xs font-semibold text-brand-300 hover:bg-brand-500/25"
              >
                Open GoatCounter
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}

            {isAdminSession ? (
              <Link
                href="/admin/settings"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                Admin Settings
              </Link>
            ) : (
              <Button
                variant="outline"
                size="sm"
                className="border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
                onClick={handleLock}
              >
                <LogOut className="h-3.5 w-3.5" />
                Lock
              </Button>
            )}
          </div>
        </div>
      </header>

      <main className="page-container space-y-6 py-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Site Traffic Overview</h1>
            <p className="text-sm text-text-secondary">
              Last {days} days across public pages, booking portal, and captain dashboard
            </p>
          </div>
          <div className="flex items-center gap-2">
            {data?.goatcounter_api_connected ? (
              <Badge variant="success">GoatCounter Connected</Badge>
            ) : data?.goatcounter_configured ? (
              <Badge variant="warning">Tracker Active • API Needs Token</Badge>
            ) : (
              <Badge variant="error">GoatCounter Not Configured</Badge>
            )}
          </div>
        </div>

        {summaryQuery.isLoading ? (
          <LoadingSpinner label="Fetching analytics..." />
        ) : (
          <>
            {data?.goatcounter_error && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                <p className="font-semibold">GoatCounter Setup Notice</p>
                <p className="mt-1 text-xs leading-relaxed text-amber-800">
                  {data.goatcounter_error} Configure these values in{" "}
                  <Link href="/admin/settings" className="font-semibold text-brand-700 underline">
                    Admin Console → Site &amp; Analytics
                  </Link>
                  .
                </p>
              </div>
            )}

            {/* KPI Summary Row */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardContent className="flex items-center justify-between pt-6">
                  <div>
                    <p className="text-xs font-medium text-text-muted">Pageviews ({days}d)</p>
                    <p className="mt-1 text-2xl font-extrabold text-text-primary">
                      {(data?.total_pageviews ?? 0).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                    <BarChart3 className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="flex items-center justify-between pt-6">
                  <div>
                    <p className="text-xs font-medium text-text-muted">Visitor Sessions ({days}d)</p>
                    <p className="mt-1 text-2xl font-extrabold text-text-primary">
                      {(data?.total_visitors ?? 0).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
                    <Globe className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="flex items-center justify-between pt-6">
                  <div>
                    <p className="text-xs font-medium text-text-muted">Rides Today / Total</p>
                    <p className="mt-1 text-2xl font-extrabold text-text-primary">
                      {(data?.platform_metrics?.rides_today ?? 0).toLocaleString()}{" "}
                      <span className="text-sm font-medium text-text-muted">
                        / {(data?.platform_metrics?.total_rides ?? 0).toLocaleString()}
                      </span>
                    </p>
                  </div>
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
                    <Activity className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="flex items-center justify-between pt-6">
                  <div>
                    <p className="text-xs font-medium text-text-muted">Users &amp; Approved Captains</p>
                    <p className="mt-1 text-2xl font-extrabold text-text-primary">
                      {(data?.platform_metrics?.total_passengers ?? 0).toLocaleString()}{" "}
                      <span className="text-sm font-medium text-text-muted">
                        / {(data?.platform_metrics?.approved_captains ?? 0).toLocaleString()}
                      </span>
                    </p>
                  </div>
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-50 text-purple-600">
                    <Users className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Daily Pageviews Chart */}
            <Card>
              <CardHeader>
                <CardTitle>Daily Pageviews</CardTitle>
                <CardDescription>
                  Daily visit volume pulled from GoatCounter API ({days}-day window)
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data?.daily_stats && data.daily_stats.length > 0 ? (
                  <div className="flex h-48 items-end gap-1.5 overflow-x-auto pt-4 pb-2">
                    {data.daily_stats.map((item) => {
                      const heightPct = Math.max(4, Math.round((item.count / maxDaily) * 100));
                      return (
                        <div
                          key={item.day}
                          className="group flex min-w-[20px] flex-1 flex-col items-center gap-1.5"
                          title={`${item.day}: ${item.count} views`}
                        >
                          <span className="text-[10px] font-semibold text-text-secondary opacity-0 transition-opacity group-hover:opacity-100">
                            {item.count}
                          </span>
                          <div className="flex h-32 w-full items-end rounded-t-md bg-surface-tertiary px-0.5">
                            <div
                              className="w-full rounded-t-md bg-brand-500 transition-all group-hover:bg-brand-600"
                              style={{ height: `${heightPct}%` }}
                            />
                          </div>
                          <span className="text-[10px] text-text-muted">
                            {item.day.slice(5)}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="py-8 text-center text-sm text-text-muted">
                    No daily traffic buckets recorded yet for this window.
                  </p>
                )}
              </CardContent>
            </Card>

            {/* Top Pages + Browsers */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Top Visited Pages</CardTitle>
                  <CardDescription>Most visited routes on Reisen</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {data?.top_pages && data.top_pages.length > 0 ? (
                    data.top_pages.map((page) => {
                      const pct = Math.max(4, Math.round((page.count / maxPageCount) * 100));
                      return (
                        <div key={`${page.path}-${page.title}`} className="space-y-1">
                          <div className="flex items-center justify-between text-sm">
                            <span className="truncate font-mono text-xs font-medium text-text-primary">
                              {page.path}
                            </span>
                            <span className="ml-2 font-semibold text-text-primary">
                              {page.count.toLocaleString()}
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-surface-tertiary">
                            <div
                              className="h-full rounded-full bg-brand-500"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })
                  ) : (
                    <p className="py-6 text-center text-sm text-text-muted">
                      No page statistics available yet.
                    </p>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Browsers &amp; Platform Snapshot</CardTitle>
                  <CardDescription>Visitor browsers and live backend entity totals</CardDescription>
                </CardHeader>
                <CardContent className="space-y-5">
                  <div className="space-y-2.5">
                    {data?.browsers && data.browsers.length > 0 ? (
                      data.browsers.map((browser) => {
                        const pct = Math.max(3, Math.round((browser.count / totalBrowsers) * 100));
                        return (
                          <div key={browser.name} className="space-y-1">
                            <div className="flex items-center justify-between text-sm">
                              <span className="font-medium text-text-primary">{browser.name}</span>
                              <span className="text-xs font-semibold text-text-secondary">
                                {browser.count.toLocaleString()} ({pct}%)
                              </span>
                            </div>
                            <div className="h-2 w-full overflow-hidden rounded-full bg-surface-tertiary">
                              <div
                                className="h-full rounded-full bg-slate-800"
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                          </div>
                        );
                      })
                    ) : (
                      <p className="py-3 text-sm text-text-muted">
                        No browser telemetry collected yet.
                      </p>
                    )}
                  </div>

                  <div className="grid grid-cols-3 gap-3 border-t border-surface-border pt-4 text-center">
                    <div className="rounded-xl bg-surface-secondary p-3">
                      <Building2 className="mx-auto mb-1 h-4 w-4 text-brand-500" />
                      <p className="text-lg font-bold text-text-primary">
                        {data?.platform_metrics?.active_cities ?? 0}
                      </p>
                      <p className="text-[11px] text-text-muted">Active Cities</p>
                    </div>
                    <div className="rounded-xl bg-surface-secondary p-3">
                      <Bike className="mx-auto mb-1 h-4 w-4 text-brand-500" />
                      <p className="text-lg font-bold text-text-primary">
                        {data?.platform_metrics?.total_captains ?? 0}
                      </p>
                      <p className="text-[11px] text-text-muted">Total Captains</p>
                    </div>
                    <div className="rounded-xl bg-surface-secondary p-3">
                      <ShieldCheck className="mx-auto mb-1 h-4 w-4 text-brand-500" />
                      <p className="text-lg font-bold text-text-primary">
                        {data?.platform_metrics?.approved_captains ?? 0}
                      </p>
                      <p className="text-[11px] text-text-muted">Verified Captains</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
