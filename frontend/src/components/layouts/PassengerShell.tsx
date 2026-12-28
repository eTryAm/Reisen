"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { CalendarCheck2, Car, Clock, Home, LogOut, Shield, User } from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { useAuthStore } from "@/store/authStore";
import { apiClient } from "@/lib/api-client";
import { useLogout } from "@/hooks/useAuth";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { NotificationBell } from "@/components/shared/NotificationBell";
import { PushNotificationControl } from "@/components/shared/PushNotificationControl";
import { syncExistingPushSubscription } from "@/lib/web-push";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/ride", label: "Home", icon: Home },
  { href: "/cars", label: "Rent Car", icon: Car },
  { href: "/rentals", label: "Rentals", icon: CalendarCheck2 },
  { href: "/ride/history", label: "My Rides", icon: Clock },
  { href: "/profile", label: "Profile", icon: User },
];

export function PassengerShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const logout = useLogout();
  const { isAuthenticated, userType, checkAuth } = useAuthStore();
  const [mounted, setMounted] = React.useState(false);
  const [sessionReady, setSessionReady] = React.useState(false);

  React.useEffect(() => {
    setMounted(true);
  }, []);

  React.useEffect(() => {
    if (!mounted) return;
    let active = true;
    const verify = async () => {
      const ok = await apiClient.ensureValidSession();
      if (!active) return;
      if (!ok || userType !== "passenger") {
        router.replace("/auth/passenger");
      } else {
        setSessionReady(true);
      }
    };
    void verify();
    return () => {
      active = false;
    };
  }, [mounted, isAuthenticated, userType, router]);

  const authorized =
    mounted && sessionReady && isAuthenticated && userType === "passenger" && checkAuth();

  React.useEffect(() => {
    if (!authorized) return;
    void syncExistingPushSubscription("passenger");
  }, [authorized]);

  useReisenSocket({ enabled: authorized && pathname !== "/ride" });

  if (!mounted) {
    return <LoadingSpinner overlay label="Loading Reisen..." />;
  }

  if (!authorized) {
    return <LoadingSpinner overlay label="Redirecting..." />;
  }

  return (
    <div className="flex min-h-screen w-full max-w-full flex-col overflow-x-clip bg-surface-secondary pb-16 md:pb-0">
      {/* Light Top Header */}
      <header className="sticky top-0 z-30 w-full border-b border-surface-border bg-surface-primary">
        <div className="page-container flex h-14 items-center justify-between gap-2 sm:h-16 sm:gap-4">
          <Link href="/ride" className="flex shrink-0 items-center">
            <ReisenLogo size="md" />
          </Link>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            <nav className="hidden items-center gap-1.5 md:flex">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/ride"
                    ? pathname === "/ride"
                    : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-brand-50 text-brand-600"
                        : "text-text-secondary hover:bg-surface-tertiary hover:text-text-primary"
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>

            <Link
              href="/profile#safety"
              className="inline-flex items-center gap-1.5 rounded-lg border border-surface-border px-2.5 py-1.5 text-xs font-medium text-text-secondary transition-colors hover:bg-surface-secondary hover:text-brand-600"
              title="Safety & SOS"
            >
              <Shield className="h-3.5 w-3.5 text-brand-500" />
              <span className="hidden sm:inline">Safety</span>
            </Link>

            <NotificationBell pushRole="passenger" />

            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-text-secondary transition-colors hover:bg-surface-tertiary hover:text-text-primary"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>
      </header>

      <PushNotificationControl userType="passenger" variant="compact" />

      {/* Main Content */}
      <main className="w-full min-w-0 flex-1">{children}</main>

      {/* Dark Mobile Bottom Navigation Bar */}
      <nav className="fixed inset-x-0 bottom-0 z-40 w-full max-w-full border-t border-slate-800 bg-slate-950 text-slate-300 md:hidden">
        <div className="grid h-16 w-full grid-cols-5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/ride"
                ? pathname === "/ride"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex min-w-0 flex-col items-center justify-center gap-1 px-1 text-[11px] font-medium leading-tight transition-colors",
                  active ? "text-brand-400" : "text-slate-400 hover:text-white"
                )}
              >
                <Icon className="h-5 w-5 shrink-0" />
                <span className="max-w-full truncate">{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
