"use client";

import {
  AlertCircle,
  AlertTriangle,
  IndianRupee,
  RefreshCw,
  TrendingUp,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useCaptainEarnings } from "@/hooks/useCaptain";
import { formatINR } from "@/lib/utils";

export default function CaptainEarningsPage() {
  const earningsQuery = useCaptainEarnings();

  if (earningsQuery.isLoading) {
    return (
      <div className="py-16">
        <LoadingSpinner label="Loading earnings..." />
      </div>
    );
  }

  if (earningsQuery.isError) {
    return (
      <Card className="mx-auto max-w-3xl border-red-200 bg-red-50/40">
        <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
          <AlertTriangle className="h-8 w-8 text-status-error" />
          <p className="text-sm font-semibold text-text-primary">
            {extractApiErrorMessage(earningsQuery.error)}
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => earningsQuery.refetch()}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const summary = earningsQuery.data ?? {
    total_earned_paise: 0,
    month_earned_paise: 0,
    week_earned_paise: 0,
    today_earned_paise: 0,
    outstanding_dues_paise: 0,
    today_rides_count: 0,
    today_hours_online: 0,
    recent_collections: [],
  };

  const cards = [
    { label: "Total Earned (All Time)", value: summary.total_earned_paise },
    { label: "This Month", value: summary.month_earned_paise },
    { label: "This Week", value: summary.week_earned_paise },
    { label: "Today", value: summary.today_earned_paise },
  ];

  const collections = summary.recent_collections ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-text-primary">Earnings</h1>
        <p className="mt-1 text-sm text-text-secondary">
          Track your ride payouts, platform commissions, and settlement dues.
        </p>
      </div>

      {/* Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((item) => (
          <Card key={item.label}>
            <CardContent className="p-5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-text-secondary">
                  {item.label}
                </p>
                <IndianRupee className="h-4 w-4 text-brand-500" />
              </div>
              <p className="mt-2 text-2xl font-bold text-text-primary">
                {formatINR(item.value)}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Outstanding Dues Card */}
      <Card className="border-amber-300 bg-amber-50">
        <CardContent className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
            <div>
              <h2 className="text-base font-semibold text-amber-950">
                Outstanding Platform Dues
              </h2>
              <p className="text-sm text-amber-800">
                Commission owed on cash-collected rides. Settle weekly to avoid
                dispatch holds.
              </p>
            </div>
          </div>
          <p className="text-2xl font-extrabold text-amber-900">
            {formatINR(summary.outstanding_dues_paise)}
          </p>
        </CardContent>
      </Card>

      {/* Recent Completed Rides Table */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="flex items-center gap-2 text-lg">
            <TrendingUp className="h-5 w-5 text-brand-500" />
            Recent Cash Collections
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                <tr>
                  <th className="px-6 py-3 font-semibold">Ride ID</th>
                  <th className="px-6 py-3 font-semibold">Route</th>
                  <th className="px-6 py-3 font-semibold">Collected</th>
                  <th className="px-6 py-3 text-right font-semibold">Fare</th>
                  <th className="px-6 py-3 text-right font-semibold">
                    Commission
                  </th>
                  <th className="px-6 py-3 text-right font-semibold">
                    Net Earning
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {collections.map((row) => (
                  <tr
                    key={row.ride_id}
                    className="hover:bg-surface-secondary/50"
                  >
                    <td className="px-6 py-4 font-mono text-xs font-semibold text-text-primary">
                      {row.ride_id.slice(0, 8)}
                    </td>
                    <td className="px-6 py-4 font-medium text-text-primary">
                      {row.pickup_address && row.destination_address
                        ? `${row.pickup_address} → ${row.destination_address}`
                        : "Completed Trip"}
                    </td>
                    <td className="px-6 py-4 text-text-secondary">
                      {new Date(row.collected_at).toLocaleString("en-IN", {
                        day: "numeric",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td className="px-6 py-4 text-right font-medium">
                      {formatINR(row.total_fare_paise)}
                    </td>
                    <td className="px-6 py-4 text-right text-status-error">
                      -{formatINR(row.commission_paise)}
                    </td>
                    <td className="px-6 py-4 text-right font-bold text-status-success">
                      {formatINR(row.captain_earning_paise)}
                    </td>
                  </tr>
                ))}
                {collections.length === 0 && (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-6 py-10 text-center text-sm text-text-muted"
                    >
                      No completed ride collections yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
