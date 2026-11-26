"use client";

import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bike,
  CheckCircle2,
  Clock,
  IndianRupee,
  RefreshCw,
  ShieldAlert,
  Users,
  XCircle,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { formatINR, timeAgo } from "@/lib/utils";
import { extractApiErrorMessage, useAdminDashboardStats } from "@/hooks/useAdmin";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";

interface ActivityLogRow {
  id: string;
  action_type: string;
  description: string;
  created_at: string;
}

const emptyStats = {
  total_passengers: 0,
  total_captains: 0,
  approved_captains: 0,
  pending_approvals: 0,
  total_rides: 0,
  active_rides: 0,
  completed_today: 0,
  cancelled_today: 0,
  platform_commission_today_paise: 0,
  total_fare_today_paise: 0,
  outstanding_settlements_paise: 0,
};

export default function AdminDashboardPage() {
  const selectedCityId = useAdminScopeStore((s) => s.selectedCityId);
  const { data, isLoading, isError, error, refetch } = useAdminDashboardStats(
    selectedCityId || undefined
  );
  const activityQuery = useQuery({
    queryKey: ["admin", "activity-logs", selectedCityId],
    queryFn: () =>
      apiClient.get<ActivityLogRow[]>(
        "/admin/activity-logs",
        selectedCityId ? { city_id: selectedCityId, limit: 10 } : { limit: 10 }
      ),
    retry: 1,
  });
  const stats = data ?? emptyStats;

  const peopleAndCaptainStats = [
    {
      label: "Total Passengers",
      value: stats.total_passengers.toLocaleString("en-IN"),
      icon: Users,
      tone: "text-status-info bg-blue-50",
    },
    {
      label: "Total Captains",
      value: stats.total_captains.toLocaleString("en-IN"),
      icon: Bike,
      tone: "text-brand-600 bg-brand-50",
    },
    {
      label: "Approved Captains",
      value: stats.approved_captains.toLocaleString("en-IN"),
      icon: CheckCircle2,
      tone: "text-status-success bg-green-50",
    },
    {
      label: "Pending Approvals",
      value: stats.pending_approvals.toLocaleString("en-IN"),
      icon: ShieldAlert,
      tone: "text-status-warning bg-amber-50",
    },
  ];

  const rideStats = [
    {
      label: "Total Rides",
      value: stats.total_rides.toLocaleString("en-IN"),
      icon: Bike,
      tone: "text-slate-700 bg-slate-100",
    },
    {
      label: "Active Rides",
      value: stats.active_rides.toLocaleString("en-IN"),
      icon: Activity,
      tone: "text-brand-600 bg-brand-50",
    },
    {
      label: "Completed Today",
      value: stats.completed_today.toLocaleString("en-IN"),
      icon: CheckCircle2,
      tone: "text-status-success bg-green-50",
    },
    {
      label: "Cancelled Today",
      value: stats.cancelled_today.toLocaleString("en-IN"),
      icon: XCircle,
      tone: "text-status-error bg-red-50",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Operations Overview
          </h1>
          <p className="text-sm text-text-secondary">
            Real-time snapshot of captains, rides, and platform revenue.
          </p>
        </div>

        {/* Quick Actions */}
        <div className="flex flex-wrap gap-3">
          <Link
            href="/admin/captains?status=pending_verification"
            className="inline-flex items-center gap-2 rounded-lg bg-brand-500 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-brand-600"
          >
            View pending captains
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/admin/rides"
            className="inline-flex items-center gap-2 rounded-lg border border-surface-border bg-surface-primary px-4 py-2 text-sm font-semibold text-text-primary hover:bg-surface-secondary"
          >
            View active rides
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {/* Error Alert if API fails */}
      {isError && (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="flex items-center gap-2.5 text-sm text-red-900">
              <AlertTriangle className="h-4 w-4 text-status-error shrink-0" />
              <span>{extractApiErrorMessage(error, "Unable to fetch dashboard metrics.")}</span>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => refetch()}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Stats Grid Row 1 */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {peopleAndCaptainStats.map((stat) => {
          const Icon = stat.icon;
          return (
            <Card key={stat.label}>
              <CardContent className="flex items-center justify-between p-5">
                {isLoading ? (
                  <div className="h-12 w-full animate-pulse rounded-lg bg-surface-tertiary" />
                ) : (
                  <>
                    <div>
                      <p className="text-xs font-medium text-text-secondary">
                        {stat.label}
                      </p>
                      <p className="mt-1.5 text-2xl font-bold text-text-primary">
                        {stat.value}
                      </p>
                    </div>
                    <div
                      className={`flex h-11 w-11 items-center justify-center rounded-xl ${stat.tone}`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Stats Grid Row 2 */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {rideStats.map((stat) => {
          const Icon = stat.icon;
          return (
            <Card key={stat.label}>
              <CardContent className="flex items-center justify-between p-5">
                {isLoading ? (
                  <div className="h-12 w-full animate-pulse rounded-lg bg-surface-tertiary" />
                ) : (
                  <>
                    <div>
                      <p className="text-xs font-medium text-text-secondary">
                        {stat.label}
                      </p>
                      <p className="mt-1.5 text-2xl font-bold text-text-primary">
                        {stat.value}
                      </p>
                    </div>
                    <div
                      className={`flex h-11 w-11 items-center justify-center rounded-xl ${stat.tone}`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Revenue Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card className="border-brand-200 bg-brand-50/40">
          <CardContent className="p-5">
            {isLoading ? (
              <div className="h-14 animate-pulse rounded-lg bg-surface-tertiary" />
            ) : (
              <>
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-brand-700">
                  <span>Platform Commission Today</span>
                  <IndianRupee className="h-4 w-4" />
                </div>
                <p className="mt-2 text-3xl font-extrabold text-brand-600">
                  {formatINR(stats.platform_commission_today_paise)}
                </p>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            {isLoading ? (
              <div className="h-14 animate-pulse rounded-lg bg-surface-tertiary" />
            ) : (
              <>
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-text-secondary">
                  <span>Total Fare Today</span>
                  <IndianRupee className="h-4 w-4 text-status-success" />
                </div>
                <p className="mt-2 text-3xl font-extrabold text-text-primary">
                  {formatINR(stats.total_fare_today_paise)}
                </p>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            {isLoading ? (
              <div className="h-14 animate-pulse rounded-lg bg-surface-tertiary" />
            ) : (
              <>
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-text-secondary">
                  <span>Outstanding Settlements</span>
                  <Clock className="h-4 w-4 text-status-warning" />
                </div>
                <p className="mt-2 text-3xl font-extrabold text-text-primary">
                  {formatINR(stats.outstanding_settlements_paise)}
                </p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recent Activity */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Recent Admin Activity</CardTitle>
        </CardHeader>
        <CardContent>
          {activityQuery.isLoading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <div
                  key={i}
                  className="h-10 animate-pulse rounded-lg bg-surface-tertiary"
                />
              ))}
            </div>
          ) : (activityQuery.data ?? []).length === 0 ? (
            <p className="py-6 text-center text-sm text-text-muted">
              No admin activity logged yet.
            </p>
          ) : (
            <div className="divide-y divide-surface-border">
              {(activityQuery.data ?? []).map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-4 py-3.5 first:pt-0 last:pb-0"
                >
                  <div className="flex items-center gap-3">
                    <Badge variant="info">{item.action_type}</Badge>
                    <span className="text-sm font-medium text-text-primary">
                      {item.description}
                    </span>
                  </div>
                  <span className="shrink-0 text-xs text-text-muted">
                    {timeAgo(item.created_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
