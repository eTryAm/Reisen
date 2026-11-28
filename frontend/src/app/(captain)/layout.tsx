"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import * as Switch from "@radix-ui/react-switch";
import {
  AlertTriangle,
  Bike,
  Clock,
  FileText,
  IndianRupee,
  LayoutDashboard,
  LogOut,
  User,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { CaptainStatusIndicator } from "@/components/shared/CaptainStatusIndicator";
import { NotificationBell } from "@/components/shared/NotificationBell";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { apiClient } from "@/lib/api-client";
import { useLogout } from "@/hooks/useAuth";
import { useAuthStore } from "@/store/authStore";
import {
  useCaptainProfile,
  useToggleCaptainAvailability,
} from "@/hooks/useCaptain";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { toast } from "@/components/ui/Toast";

const captainNav = [
  { href: "/captain", label: "Dashboard", icon: LayoutDashboard },
  { href: "/captain/rides", label: "Ride History", icon: Clock },
  { href: "/captain/earnings", label: "Earnings", icon: IndianRupee },
  { href: "/captain/documents", label: "Documents", icon: FileText },
  { href: "/captain/profile", label: "Profile", icon: User },
];

export default function CaptainLayout({
  children,
}: {
  children: React.ReactNode;
}) {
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
  const isCaptainSession = mounted && sessionReady && hasToken && userType === "captain";

  React.useEffect(() => {
    if (!mounted) return;
    let active = true;
    const verify = async () => {
      const ok = await apiClient.ensureValidSession();
      if (!active) return;
      if (!ok || userType !== "captain") {
        router.replace("/auth/captain");
      } else {
        setSessionReady(true);
      }
    };
    void verify();
    return () => {
      active = false;
    };
  }, [mounted, userType, router]);

  const profileQuery = useCaptainProfile(isCaptainSession);
  const toggleAvailability = useToggleCaptainAvailability();

  useReisenSocket({ enabled: isCaptainSession && pathname !== "/captain" });

  if (!mounted || !isCaptainSession) {
    return <LoadingSpinner overlay label="Checking captain session..." />;
  }

  const profile = profileQuery.data;
  const isOnline = Boolean(profile?.is_online);
  const captainStatus = profile?.status ?? "pending_verification";
  const isApproved = captainStatus === "approved";

  const handleToggleOnline = (checked: boolean) => {
    if (checked && !isApproved) {
      toast.error(
        "Approval required",
        profile?.online_block_reason ||
          "Complete your profile, bike, and KYC documents to get admin approval."
      );
      return;
    }
    if (typeof window !== "undefined" && navigator.geolocation && checked) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          toggleAvailability.mutate({
            is_online: checked,
            latitude: Number(pos.coords.latitude.toFixed(6)),
            longitude: Number(pos.coords.longitude.toFixed(6)),
          });
        },
        () => {
          toggleAvailability.mutate({ is_online: checked });
        },
        { timeout: 4000 }
      );
    } else {
      toggleAvailability.mutate({ is_online: checked });
    }
  };

  return (
    <div className="flex min-h-screen bg-surface-secondary pb-16 lg:pb-0">
      {/* Dark Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col bg-slate-950 text-slate-200 lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-800 px-6">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white">
            <Bike className="h-5 w-5" />
          </div>
          <div>
            <span className="text-lg font-extrabold tracking-tight text-white">
              Reisen
            </span>
            <span className="ml-2 rounded bg-brand-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-brand-400">
              Captain
            </span>
          </div>
        </div>

        {/* Online/Offline Toggle */}
        <div className="m-4 rounded-xl border border-slate-800 bg-slate-900 p-4">
          <div className="flex items-center justify-between">
            <div className="space-y-1">
              <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Duty Status
              </p>
              <CaptainStatusIndicator
                status={
                  !isOnline
                    ? "offline"
                    : profile?.is_available === false
                    ? "busy"
                    : "online"
                }
                className="[&>span:last-child]:text-white"
              />
            </div>
            <Switch.Root
              checked={isOnline}
              disabled={toggleAvailability.isPending || profileQuery.isLoading}
              onCheckedChange={handleToggleOnline}
              aria-label="Toggle captain online status"
              className={cn(
                "relative h-7 w-12 cursor-pointer rounded-full transition-colors focus-ring disabled:opacity-50",
                isOnline ? "bg-captain-online" : "bg-slate-700"
              )}
            >
              <Switch.Thumb
                className={cn(
                  "block h-5 w-5 rounded-full bg-white shadow transition-transform",
                  isOnline ? "translate-x-6" : "translate-x-1"
                )}
              />
            </Switch.Root>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-2">
          {captainNav.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/captain"
                ? pathname === "/captain"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors",
                  active
                    ? "bg-brand-500 text-white"
                    : "text-slate-400 hover:bg-slate-900 hover:text-white"
                )}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4">
          {profile?.full_name && (
            <p className="mb-2 truncate px-3.5 text-xs text-slate-400">
              {profile.full_name} • {profile.city_name || "No city set"}
            </p>
          )}
          <button
            type="button"
            onClick={logout}
            className="flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium text-slate-400 transition-colors hover:bg-slate-900 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Mobile Top Bar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-surface-border bg-slate-950 px-4 text-white lg:hidden">
          <Link href="/captain" className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-500 text-white">
              <Bike className="h-4 w-4" />
            </div>
            <span className="text-lg font-bold">Reisen Captain</span>
          </Link>

          <div className="flex items-center gap-3">
            <CaptainStatusIndicator
              status={isOnline ? "online" : "offline"}
              className="[&>span:last-child]:text-white"
            />
            <Switch.Root
              checked={isOnline}
              disabled={toggleAvailability.isPending || profileQuery.isLoading}
              onCheckedChange={handleToggleOnline}
              aria-label="Toggle captain online status"
              className={cn(
                "relative h-6 w-11 cursor-pointer rounded-full transition-colors disabled:opacity-50",
                isOnline ? "bg-captain-online" : "bg-slate-700"
              )}
            >
              <Switch.Thumb
                className={cn(
                  "block h-4 w-4 rounded-full bg-white shadow transition-transform",
                  isOnline ? "translate-x-6" : "translate-x-1"
                )}
              />
            </Switch.Root>
            <NotificationBell dark />
          </div>
        </header>

        {/* Desktop Top Utility Bar */}
        <header className="hidden lg:flex h-14 items-center justify-between border-b border-surface-border bg-surface-primary px-8">
          <p className="text-xs font-medium text-text-secondary">
            Captain Partner Portal • {profile?.city_name || "Onboarding"}
          </p>
          <NotificationBell />
        </header>

        {/* Verification Banner */}
        {profile && !isApproved && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-amber-200 bg-amber-50 px-6 py-3 text-sm text-amber-900">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                <strong className="capitalize">
                  {captainStatus.replace("_", " ")}:
                </strong>{" "}
                {profile.online_block_reason ||
                  "Complete your profile, vehicle registration, and KYC documents to go online."}
              </span>
            </div>
            <div className="flex items-center gap-3 shrink-0">
              <Link
                href="/captain/profile"
                className="font-semibold text-amber-900 underline"
              >
                Profile &amp; Bike
              </Link>
              <Link
                href="/captain/documents"
                className="font-semibold text-amber-900 underline"
              >
                Minimal KYC (1 Doc)
              </Link>
            </div>
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-800 bg-slate-950 lg:hidden">
        <div className="grid h-16 grid-cols-5">
          {captainNav.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/captain"
                ? pathname === "/captain"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex flex-col items-center justify-center gap-1 text-[11px] font-medium transition-colors",
                  active ? "text-brand-400" : "text-slate-400 hover:text-white"
                )}
              >
                <Icon className="h-4 w-4" />
                <span className="truncate">{item.label.split(" ")[0]}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
