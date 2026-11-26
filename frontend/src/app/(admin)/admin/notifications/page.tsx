"use client";

import * as React from "react";
import { Bell, Send } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { useAdminCities } from "@/hooks/useAdmin";
import {
  useBroadcastNotification,
  useNotifications,
} from "@/hooks/usePlatform";
import { timeAgo } from "@/lib/utils";

export default function AdminNotificationsPage() {
  const citiesQuery = useAdminCities();
  const notificationsQuery = useNotifications(0, 30);
  const broadcast = useBroadcastNotification();

  const [target, setTarget] = React.useState<
    "all_passengers" | "all_captains" | "all_users"
  >("all_users");
  const [cityId, setCityId] = React.useState("");
  const [subject, setSubject] = React.useState("");
  const [body, setBody] = React.useState("");

  const handleBroadcast = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subject.trim() || !body.trim()) return;
    await broadcast.mutateAsync({
      target,
      city_id: cityId || null,
      subject: subject.trim(),
      body: body.trim(),
    });
    setSubject("");
    setBody("");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-text-primary">
          Notifications &amp; Broadcasts
        </h1>
        <p className="mt-1 text-sm text-text-secondary">
          Send operational announcements over WebSocket &amp; in-app inbox to
          passengers or captains.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Broadcast Form */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Send className="h-5 w-5 text-brand-500" />
              Send Broadcast
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleBroadcast} className="space-y-4">
              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  Target Audience
                </label>
                <select
                  value={target}
                  onChange={(e) =>
                    setTarget(e.target.value as typeof target)
                  }
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                >
                  <option value="all_users">All Passengers &amp; Captains</option>
                  <option value="all_passengers">All Passengers</option>
                  <option value="all_captains">All Captains</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  City Filter (optional)
                </label>
                <select
                  value={cityId}
                  onChange={(e) => setCityId(e.target.value)}
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                >
                  <option value="">All Cities</option>
                  {(citiesQuery.data ?? []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>

              <Input
                label="Subject"
                placeholder="Peak hour incentives live in Bengaluru!"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                required
              />

              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  Message Body
                </label>
                <textarea
                  rows={4}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                  placeholder="Write your announcement..."
                  required
                  className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
                />
              </div>

              <Button
                type="submit"
                className="w-full"
                isLoading={broadcast.isPending}
                leftIcon={<Send className="h-4 w-4" />}
              >
                Dispatch Broadcast
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Admin Inbox */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Bell className="h-5 w-5 text-brand-500" />
              Your Notification Inbox
            </CardTitle>
          </CardHeader>
          <CardContent className="divide-y divide-surface-border">
            {(notificationsQuery.data ?? []).map((n) => (
              <div key={n.id} className="py-3.5 first:pt-0 last:pb-0">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-text-primary">
                    {n.subject}
                  </p>
                  <Badge variant="default">{timeAgo(n.created_at)}</Badge>
                </div>
                <p className="mt-1 text-xs text-text-secondary">{n.body}</p>
              </div>
            ))}
            {(notificationsQuery.data ?? []).length === 0 && (
              <p className="py-8 text-center text-sm text-text-muted">
                No notifications received yet.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
