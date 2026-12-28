"use client";

import * as React from "react";
import { Bell, BellOff, BellRing, CheckCircle2, Loader2 } from "lucide-react";
import {
  getPushStatus,
  subscribeToWebPush,
  type PushStatusSnapshot,
} from "@/lib/web-push";
import { toast } from "@/components/ui/Toast";
import { cn } from "@/lib/utils";

interface PushNotificationControlProps {
  userType: "passenger" | "captain";
  variant?: "compact" | "card";
  className?: string;
}

const INITIAL_STATUS: PushStatusSnapshot = {
  supported: false,
  backendEnabled: false,
  environment: null,
  permission: "unsupported",
  subscribed: false,
  appScope: null,
  reason: null,
};

function describeStatus(snapshot: PushStatusSnapshot): {
  label: string;
  detail: string;
  tone: "ok" | "cta" | "warn" | "muted";
} {
  if (!snapshot.supported) {
    return {
      label: "Alerts unsupported",
      detail: "This browser does not support Web Push notifications.",
      tone: "muted",
    };
  }
  if (snapshot.reason === "scope_mismatch") {
    return {
      label: "Wrong portal",
      detail: "Open this account on its dedicated Reisen portal for alerts.",
      tone: "muted",
    };
  }
  if (snapshot.permission === "denied") {
    return {
      label: "Alerts blocked",
      detail: "Notifications are blocked in browser/app settings.",
      tone: "warn",
    };
  }
  if (!snapshot.backendEnabled) {
    return {
      label: "Alerts paused",
      detail: "Push notifications are currently disabled by server config.",
      tone: "muted",
    };
  }
  if (snapshot.subscribed && snapshot.permission === "granted") {
    return {
      label: "Alerts enabled",
      detail: "Ride updates can arrive even when the app is closed.",
      tone: "ok",
    };
  }
  return {
    label: "Enable alerts",
    detail: "Get instant ride updates even when the app is closed.",
    tone: "cta",
  };
}

export function PushNotificationControl({
  userType,
  variant = "compact",
  className,
}: PushNotificationControlProps) {
  const [status, setStatus] = React.useState<PushStatusSnapshot>(INITIAL_STATUS);
  const [loaded, setLoaded] = React.useState(false);
  const [subscribing, setSubscribing] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    getPushStatus(userType)
      .then((snap) => {
        if (!active) return;
        setStatus(snap);
        setLoaded(true);
      })
      .catch(() => {
        if (!active) return;
        setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, [userType]);

  const handleEnable = async () => {
    setSubscribing(true);
    try {
      const updated = await subscribeToWebPush(userType);
      setStatus(updated);
      if (updated.subscribed) {
        toast.success(
          "Notifications enabled",
          userType === "captain"
            ? "You will receive Captain ride alerts on this device."
            : "You will receive Reisen ride updates on this device."
        );
      } else if (updated.permission === "denied") {
        toast.error(
          "Notifications blocked",
          "Allow notifications in your browser or Android app settings."
        );
      } else if (!updated.backendEnabled) {
        toast.info(
          "Notifications unavailable",
          "Web Push is not currently enabled on the server."
        );
      } else if (
        updated.reason === "resubscribe_failed" ||
        updated.reason === "subscribe_failed"
      ) {
        toast.error(
          "Could not enable notifications",
          "Please refresh and try enabling notifications again."
        );
      }
    } catch {
      toast.error(
        "Could not enable notifications",
        "Please try again in a moment."
      );
    } finally {
      setSubscribing(false);
    }
  };

  if (!loaded) return null;

  const info = describeStatus(status);
  const canSubscribe =
    status.supported &&
    status.backendEnabled &&
    status.appScope !== null &&
    status.permission !== "denied" &&
    !status.subscribed;

  if (variant === "card") {
    return (
      <div
        className={cn(
          "border-b border-surface-border px-4 py-2.5 text-xs",
          info.tone === "ok" && "bg-emerald-50/70",
          info.tone === "cta" && "bg-brand-50/60",
          info.tone === "warn" && "bg-amber-50/70",
          info.tone === "muted" && "bg-surface-secondary/70",
          className
        )}
      >
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="flex items-center gap-1.5 font-semibold text-text-primary">
              {info.tone === "ok" ? (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
              ) : info.tone === "warn" ? (
                <BellOff className="h-3.5 w-3.5 shrink-0 text-amber-600" />
              ) : info.tone === "cta" ? (
                <BellRing className="h-3.5 w-3.5 shrink-0 text-brand-600" />
              ) : (
                <Bell className="h-3.5 w-3.5 shrink-0 text-text-muted" />
              )}
              <span className="truncate">{info.label}</span>
            </p>
            <p className="mt-0.5 text-[11px] text-text-secondary">
              {info.detail}
            </p>
          </div>
          {canSubscribe && (
            <button
              type="button"
              onClick={handleEnable}
              disabled={subscribing}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-brand-500 px-2.5 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-brand-600 disabled:opacity-60"
            >
              {subscribing && <Loader2 className="h-3 w-3 animate-spin" />}
              Enable
            </button>
          )}
        </div>
      </div>
    );
  }

  // Compact single-line strip suitable for mobile and desktop shells
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-3 border-b border-surface-border px-4 py-1.5 text-xs sm:px-6",
        info.tone === "ok" && "bg-emerald-50/80 text-emerald-900",
        info.tone === "cta" && "bg-brand-50/90 text-slate-900",
        info.tone === "warn" && "bg-amber-50/90 text-amber-900",
        info.tone === "muted" && "bg-surface-primary text-text-secondary",
        className
      )}
    >
      <div className="flex min-w-0 items-center gap-2">
        {info.tone === "ok" ? (
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
        ) : info.tone === "warn" ? (
          <BellOff className="h-3.5 w-3.5 shrink-0 text-amber-600" />
        ) : info.tone === "cta" ? (
          <BellRing className="h-3.5 w-3.5 shrink-0 text-brand-600" />
        ) : (
          <Bell className="h-3.5 w-3.5 shrink-0 text-text-muted" />
        )}
        <span className="truncate font-medium">{info.label}</span>
        <span className="hidden truncate text-[11px] opacity-80 sm:inline">
          • {info.detail}
        </span>
      </div>
      {canSubscribe && (
        <button
          type="button"
          onClick={handleEnable}
          disabled={subscribing}
          className="inline-flex shrink-0 items-center gap-1 rounded-md bg-brand-500 px-2.5 py-1 text-[11px] font-semibold text-white transition-colors hover:bg-brand-600 disabled:opacity-60"
        >
          {subscribing && <Loader2 className="h-3 w-3 animate-spin" />}
          Enable Notifications
        </button>
      )}
    </div>
  );
}
