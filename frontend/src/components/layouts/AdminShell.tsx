"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Bell,
  Bike,
  Building2,
  Car,
  CreditCard,
  HeadphonesIcon,
  IndianRupee,
  LayoutDashboard,
  LogOut,
  MapPin,
  Receipt,
  Settings,
  Shield,
  Tag,
  Users,
  Wallet,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/Badge";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { NotificationBell } from "@/components/shared/NotificationBell";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { useCurrentUser, useLogout } from "@/hooks/useAuth";
import { apiClient } from "@/lib/api-client";
import { useAdminCities } from "@/hooks/useAdmin";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { useAuthStore } from "@/store/authStore";

const navSections = [
  {
    title: "Overview",
    items: [{ href: "/admin", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    title: "Operations",
    items: [
      { href: "/admin/rides", label: "Live & All Rides", icon: Activity },
      { href: "/admin/vehicles", label: "Vehicle Categories", icon: Bike },
      { href: "/admin/rentals", label: "Rent a Car", icon: Car },
      { href: "/admin/cities", label: "Cities", icon: Building2 },
      { href: "/admin/zones", label: "Zones", icon: MapPin },
    ],
  },
  {
    title: "People",
    items: [
      { href: "/admin/captains", label: "Captains", icon: Bike },
      { href: "/admin/passengers", label: "Passengers", icon: Users },
    ],
  },
  {
    title: "Finance",
    items: [
      { href: "/admin/fare", label: "Fare Config", icon: IndianRupee },
      { href: "/admin/ledger", label: "Ledger", icon: Receipt },
      { href: "/admin/settlements", label: "Settlements", icon: Wallet },
      { href: "/admin/promotions", label: "Promotions", icon: Tag },
    ],
  },
  {
    title: "Platform",
    items: [
      { href: "/admin/support", label: "Support", icon: HeadphonesIcon },
      { href: "/admin/notifications", label: "Notifications", icon: Bell },
      { href: "/admin/roles", label: "Roles & Reports", icon: Shield },
      { href: "/admin/settings", label: "Site & Analytics", icon: Settings },
    ],
  },
];

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const logout = useLogout();
  const { userType, checkAuth } = useAuthStore();
  const [mounted, setMounted] = React.useState(false);
  const [sessionReady, setSessionReady] = React.useState(false);

  React.useEffect(() => {
    setMounted(true);
  }, []);

  const hasToken = mounted && checkAuth();
  const isAdminSession = mounted && sessionReady && hasToken && userType === "admin";

  React.useEffect(() => {
    if (!mounted) return;
    let active = true;
    const verify = async () => {
      const ok = await apiClient.ensureValidSession();
      if (!active) return;
      if (!ok || userType !== "admin") {
        router.replace("/auth/admin");
      } else {
        setSessionReady(true);
      }
    };
    void verify();
    return () => {
      active = false;
    };
  }, [mounted, userType, router]);

  const { data: me } = useCurrentUser(isAdminSession);
  const { data: cities } = useAdminCities();
  const { selectedCityId, setSelectedCityId } = useAdminScopeStore();

  useReisenSocket({ enabled: isAdminSession });

  if (!mounted || !isAdminSession) {
    return <LoadingSpinner overlay label="Checking admin session..." />;
  }

  const displayName = me?.full_name || me?.email || "Administrator";
  const displayRole =
    me?.roles?.map((r) => r.name).join(", ") || "Operations";
  const initials =
    displayName
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() || "")
      .join("") || "AD";

  return (
    <div className="flex min-h-screen bg-surface-secondary">
      {/* Full Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-800 bg-slate-950 text-slate-300 lg:flex">
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-5">
          <Link href="/admin" className="flex items-center">
            <ReisenLogo size="sm" badge="Admin" darkSurface />
          </Link>
          <Badge variant="brand" className="text-[10px] uppercase tracking-wider">
            Admin
          </Badge>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-5">
          {navSections.map((section) => (
            <div key={section.title} className="space-y-1">
              <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                {section.title}
              </p>
              {section.items.map((item) => {
                const Icon = item.icon;
                const cleanHref = item.href.split("#")[0];
                const active =
                  item.href === "/admin"
                    ? pathname === "/admin"
                    : !item.href.includes("#") && pathname.startsWith(cleanHref);

                return (
                  <Link
                    key={item.label}
                    href={item.href}
                    className={cn(
                      "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-brand-500 text-white"
                        : "text-slate-400 hover:bg-slate-900 hover:text-white"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        {/* Admin User Footer */}
        <div className="border-t border-slate-800 p-4">
          <div className="mb-3 flex items-center gap-3 px-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-500/20 text-sm font-bold text-brand-400">
              {initials}
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-white">
                {displayName}
              </p>
              <p className="truncate text-xs text-slate-400">{displayRole}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-400 transition-colors hover:bg-slate-900 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
            Logout
          </button>
        </div>
      </aside>

      {/* Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-surface-border bg-surface-primary px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Link href="/admin" className="flex items-center lg:hidden">
              <ReisenLogo size="sm" badge="Admin" />
            </Link>
            <div className="hidden items-center gap-2 text-sm text-text-secondary sm:flex">
              <CreditCard className="h-4 w-4 text-brand-500" />
              <span>Operations Control Center</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Dynamic City Scope Selector */}
            <label className="flex items-center gap-2 text-xs font-medium text-text-secondary">
              <span className="hidden sm:inline">City Scope:</span>
              <select
                value={selectedCityId}
                onChange={(e) => setSelectedCityId(e.target.value)}
                aria-label="Select city scope"
                className="h-9 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm font-medium text-text-primary focus-ring"
              >
                <option value="">All Cities</option>
                {(cities ?? []).map((city) => (
                  <option key={city.id} value={city.id}>
                    {city.name} ({city.state})
                  </option>
                ))}
              </select>
            </label>

            <NotificationBell />

            <button
              type="button"
              onClick={logout}
              className="rounded-lg border border-surface-border px-3 py-1.5 text-xs font-medium text-text-secondary hover:bg-surface-secondary lg:hidden"
            >
              Logout
            </button>
          </div>
        </header>

        {/* Mobile Quick Nav */}
        <div className="flex gap-2 overflow-x-auto border-b border-surface-border bg-surface-primary px-4 py-2 lg:hidden">
          {[
            { href: "/admin", label: "Dashboard" },
            { href: "/admin/rides", label: "Live Rides" },
            { href: "/admin/vehicles", label: "Vehicles" },
            { href: "/admin/rentals", label: "Rent a Car" },
            { href: "/admin/cities", label: "Cities" },
            { href: "/admin/zones", label: "Zones" },
            { href: "/admin/captains", label: "Captains" },
            { href: "/admin/passengers", label: "Passengers" },
            { href: "/admin/fare", label: "Fare" },
            { href: "/admin/ledger", label: "Ledger" },
            { href: "/admin/settlements", label: "Settlements" },
            { href: "/admin/promotions", label: "Promos" },
            { href: "/admin/support", label: "Support" },
            { href: "/admin/notifications", label: "Broadcasts" },
            { href: "/admin/roles", label: "Roles" },
            { href: "/admin/settings", label: "Settings" },
          ].map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium",
                pathname === item.href
                  ? "bg-brand-500 text-white"
                  : "bg-surface-secondary text-text-secondary"
              )}
            >
              {item.label}
            </Link>
          ))}
        </div>

        <main className="flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
