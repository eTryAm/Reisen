"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Bike, Clock, Home, LogOut, Shield, User } from "lucide-react";
import { useAuthStore } from "@/store/authStore";
import { apiClient } from "@/lib/api-client";
import { useLogout } from "@/hooks/useAuth";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { NotificationBell } from "@/components/shared/NotificationBell";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/ride", label: "Home", icon: Home },
  { href: "/ride/history", label: "My Rides", icon: Clock },
  { href: "/profile", label: "Profile", icon: User },
];

export default function PassengerLayout({
  children,
}: {
  children: React.ReactNode;
}) {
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

  useReisenSocket({ enabled: authorized && pathname !== "/ride" });

  if (!mounted) {
    return <LoadingSpinner overlay label="Loading Reisen..." />;
  }

  if (!authorized) {
    return <LoadingSpinner overlay label="Redirecting..." />;
  }

  return (
    <div className="flex min-h-screen flex-col bg-surface-secondary pb-16 md:pb-0">
      {/* Light Top Header */}
      <header className="sticky top-0 z-30 border-b border-surface-border bg-surface-primary">
        <div className="page-container flex h-16 items-center justify-between gap-4">
          <Link href="/ride" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white shadow-sm">
              <Bike className="h-5 w-5" />
            </div>
            <span className="text-xl font-extrabold tracking-tight text-brand-500">
              Reisen
            </span>
          </Link>

          <div className="flex items-center gap-2">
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

            <NotificationBell />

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

      {/* Main Content */}
      <main className="flex-1">{children}</main>

      {/* Dark Mobile Bottom Navigation Bar */}
      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-800 bg-slate-950 text-slate-300 md:hidden">
        <div className="grid h-16 grid-cols-3">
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
                  "flex flex-col items-center justify-center gap-1 text-xs font-medium transition-colors",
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
