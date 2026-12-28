"use client";

import * as React from "react";
import { Bell, CheckCheck } from "lucide-react";
import {
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotifications,
  useUnreadNotificationCount,
} from "@/hooks/usePlatform";
import { cn, timeAgo } from "@/lib/utils";
import { PushNotificationControl } from "@/components/shared/PushNotificationControl";

interface NotificationBellProps {
  dark?: boolean;
  pushRole?: "passenger" | "captain";
}

export function NotificationBell({ dark = false, pushRole }: NotificationBellProps) {
  const [open, setOpen] = React.useState(false);
  const containerRef = React.useRef<HTMLDivElement | null>(null);

  const unreadQuery = useUnreadNotificationCount();
  const notificationsQuery = useNotifications(0, 15);
  const markRead = useMarkNotificationRead();
  const markAllRead = useMarkAllNotificationsRead();

  React.useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const unread = unreadQuery.data?.unread_count ?? 0;
  const items = notificationsQuery.data ?? [];

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => {
          setOpen((o) => !o);
          if (!open) notificationsQuery.refetch();
        }}
        aria-label="Notifications"
        className={cn(
          "relative inline-flex h-9 w-9 items-center justify-center rounded-lg border transition-colors",
          dark
            ? "border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
            : "border-surface-border bg-surface-primary text-text-secondary hover:bg-surface-secondary hover:text-text-primary"
        )}
      >
        <Bell className="h-4 w-4" />
        {unread > 0 && (
          <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-brand-500 px-1 text-[10px] font-bold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-80 max-w-[calc(100vw-1.5rem)] sm:w-96 overflow-hidden rounded-2xl border border-surface-border bg-white text-text-primary shadow-modal">
          <div className="flex items-center justify-between border-b border-surface-border bg-surface-secondary px-4 py-3">
            <span className="text-sm font-bold">Notifications</span>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => markAllRead.mutate()}
                disabled={markAllRead.isPending}
                className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline disabled:opacity-50"
              >
                <CheckCheck className="h-3.5 w-3.5" />
                Mark all read
              </button>
            )}
          </div>

          {pushRole && (
            <PushNotificationControl userType={pushRole} variant="card" />
          )}

          <div className="max-h-80 divide-y divide-surface-border overflow-y-auto">
            {items.length === 0 ? (
              <p className="px-4 py-8 text-center text-xs text-text-muted">
                No notifications yet.
              </p>
            ) : (
              items.map((n) => {
                const isRead = n.status === "read" || Boolean(n.read_at);
                return (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => {
                      if (!isRead) markRead.mutate(n.id);
                    }}
                    className={cn(
                      "w-full px-4 py-3 text-left transition-colors hover:bg-surface-secondary",
                      !isRead && "bg-brand-50/40"
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs font-bold text-text-primary">
                        {n.subject}
                      </p>
                      {!isRead && (
                        <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-brand-500" />
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-text-secondary line-clamp-2">
                      {n.body}
                    </p>
                    <p className="mt-1 text-[10px] text-text-muted">
                      {timeAgo(n.created_at)}
                    </p>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
