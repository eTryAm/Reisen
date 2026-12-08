"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  Building2,
  CalendarCheck2,
  Car,
  ExternalLink,
  LayoutDashboard,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Badge } from "@/components/ui/Badge";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { NotificationBell } from "@/components/shared/NotificationBell";
import { apiClient } from "@/lib/api-client";
import { useCurrentUser, useLogout } from "@/hooks/useAuth";
import { useProviderProfile } from "@/hooks/useRentals";
import { useAuthStore } from "@/store/authStore";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/provider", label: "Dashboard", icon: LayoutDashboard },
  { href: "/provider/vehicles", label: "My Fleet", icon: Car },
  { href: "/provider/bookings", label: "Bookings", icon: CalendarCheck2 },
  { href: "/provider/profile", label: "Profile & KYC", icon: Building2 },
];

export function ProviderShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const logout = useLogout();
  const { user, isAuthenticated, userType } = useAuthStore();
  const [sessionReady, setSessionReady] = React.useState(false);
  const [hydrated, setHydrated] = React.useState(false);

  React.useEffect(() => {
    setHydrated(true);
  }, []);

  useCurrentUser();
  const { data: profile } = useProviderProfile();

  React.useEffect(() => {
    let active = true;
    async function verify() {
      const valid = await apiClient.ensureValidSession();
      if (!active) return;
      if (!valid) {
        router.replace("/auth/provider");
        return;
      }
      setSessionReady(true);
    }
    verify();
    return () => {
      active = false;
    };
  }, [router]);

  React.useEffect(() => {
    if (!sessionReady || !hydrated) return;
    if (!isAuthenticated) {
      router.replace("/auth/provider");
      return;
    }
    const resolvedType = user?.user_type || userType;
    if (resolvedType && resolvedType !== "car_provider") {
      router.replace("/auth/provider");
    }
  }, [sessionReady, hydrated, isAuthenticated, user, userType, router]);

  if (!sessionReady || !hydrated || !user || user.user_type !== "car_provider") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface-secondary">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-surface-secondary">
      {/* Desktop Dark Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col bg-slate-950 text-slate-300 lg:flex">
        <div className="flex h-16 items-center border-b border-slate-800 px-5">
          <Link href="/provider">
            <ReisenLogo size="sm" badge="Partner" darkSurface />
          </Link>
        </div>

        <div className="border-b border-slate-800 px-5 py-4 space-y-1">
          <p className="truncate text-sm font-bold text-white">
            {profile?.business_name || user.full_name}
          </p>
          <div className="flex items-center gap-1.5">
            {profile?.is_verified ? (
              <Badge variant="success" className="text-[10px]">
                <ShieldCheck className="h-3 w-3" />
                Verified Partner
              </Badge>
            ) : (
              <Badge variant="warning" className="text-[10px]">
                {profile?.status || "Active"}
              </Badge>
            )}
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/provider"
                ? pathname === "/provider"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                  active
                    ? "bg-brand-500 text-white"
                    : "text-slate-300 hover:bg-slate-900 hover:text-white"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3 space-y-2">
          <Link
            href="/cars"
            className="flex items-center justify-between rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-slate-300 hover:text-white"
          >
            <span>View Public Marketplace</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </Link>
          <button
            type="button"
            onClick={logout}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-400 hover:bg-slate-900 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col pb-20 lg:pb-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-surface-border bg-surface-primary px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Link href="/provider" className="lg:hidden">
              <ReisenLogo size="sm" badge="Partner" />
            </Link>
            <span className="hidden text-sm font-semibold text-text-primary lg:inline">
              Car Rental Provider Portal
            </span>
          </div>

          <div className="flex items-center gap-3">
            <NotificationBell />
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-surface-border px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:bg-surface-secondary lg:hidden"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </header>

        {profile?.status === "suspended" && (
          <div className="border-b border-red-200 bg-red-50 px-4 py-3 text-xs text-red-900 sm:px-6">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-red-600" />
              <span>
                <strong>Account Suspended:</strong>{" "}
                {profile.suspension_reason ||
                  "Contact Reisen Admin Support. Your fleet is temporarily hidden from public listings."}
              </span>
            </div>
          </div>
        )}

        {profile?.requires_reverification && (
          <div className="border-b border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 sm:px-6">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                Your recent business identity update is pending Reisen Admin re-verification.
              </span>
            </div>
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>

      {/* Mobile Bottom Nav */}
      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-800 bg-slate-950 text-slate-300 lg:hidden">
        <div className="grid h-16 grid-cols-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/provider"
                ? pathname === "/provider"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex flex-col items-center justify-center gap-1 text-[11px] font-medium",
                  active ? "text-brand-400" : "text-slate-400 hover:text-white"
                )}
              >
                <Icon className="h-5 w-5" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
