"use client";

import * as React from "react";
import { Download, History, Shield, TrendingUp } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAdminRoles, useAdminUsers } from "@/hooks/useAdmin";
import {
  useAdminActivityLogs,
  useAdminReportsOverview,
} from "@/hooks/usePlatform";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { apiClient } from "@/lib/api-client";
import { formatINR } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

export default function AdminRolesAndReportsPage() {
  const selectedCityId = useAdminScopeStore((s) => s.selectedCityId);
  const reportsQuery = useAdminReportsOverview(selectedCityId || undefined);
  const rolesQuery = useAdminRoles();
  const usersQuery = useAdminUsers();
  const logsQuery = useAdminActivityLogs(40);
  const [exporting, setExporting] = React.useState(false);

  const handleExportCsv = async () => {
    setExporting(true);
    try {
      const blob = await apiClient.getBlob(
        "/admin/reports/export.csv",
        selectedCityId ? { city_id: selectedCityId } : undefined
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "reisen_city_report.csv";
      a.click();
      URL.revokeObjectURL(url);
      toast.success("CSV report downloaded");
    } catch {
      toast.error("Could not export CSV report");
    } finally {
      setExporting(false);
    }
  };

  const report = reportsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Roles, Audit Logs &amp; Reports
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Inspect city-level operational reports, export CSV summaries, and
            audit RBAC activity.
          </p>
        </div>

        <Button
          onClick={handleExportCsv}
          isLoading={exporting}
          leftIcon={<Download className="h-4 w-4" />}
        >
          Export Report CSV
        </Button>
      </div>

      {/* Reports Overview */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <TrendingUp className="h-5 w-5 text-brand-500" />
            Platform Reports Overview
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          {reportsQuery.isLoading ? (
            <LoadingSpinner size="sm" label="Loading report metrics..." />
          ) : report ? (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                  <p className="text-xs text-text-secondary">Total Rides</p>
                  <p className="mt-1 text-xl font-bold">{report.total_rides}</p>
                </div>
                <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                  <p className="text-xs text-text-secondary">Completed Rides</p>
                  <p className="mt-1 text-xl font-bold text-status-success">
                    {report.completed_rides}
                  </p>
                </div>
                <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                  <p className="text-xs text-text-secondary">Gross Fare</p>
                  <p className="mt-1 text-xl font-bold">
                    {formatINR(report.gross_fare_paise)}
                  </p>
                </div>
                <div className="rounded-xl border border-brand-200 bg-brand-50/40 p-4">
                  <p className="text-xs text-brand-700">Total Commission</p>
                  <p className="mt-1 text-xl font-bold text-brand-600">
                    {formatINR(report.total_commission_paise)}
                  </p>
                </div>
              </div>

              <div className="overflow-x-auto rounded-xl border border-surface-border">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                    <tr>
                      <th className="px-4 py-3 font-semibold">City</th>
                      <th className="px-4 py-3 font-semibold">Rides</th>
                      <th className="px-4 py-3 font-semibold">Completed</th>
                      <th className="px-4 py-3 font-semibold">Captains</th>
                      <th className="px-4 py-3 font-semibold">Active Zones</th>
                      <th className="px-4 py-3 text-right font-semibold">
                        Gross Fare
                      </th>
                      <th className="px-4 py-3 text-right font-semibold">
                        Commission
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-surface-border">
                    {report.cities.map((c) => (
                      <tr key={c.city_id}>
                        <td className="px-4 py-3 font-semibold">
                          {c.city_name}
                        </td>
                        <td className="px-4 py-3">{c.rides_count}</td>
                        <td className="px-4 py-3">{c.completed_count}</td>
                        <td className="px-4 py-3">{c.captains_count}</td>
                        <td className="px-4 py-3">{c.active_zones_count}</td>
                        <td className="px-4 py-3 text-right">
                          {formatINR(c.gross_fare_paise)}
                        </td>
                        <td className="px-4 py-3 text-right font-bold text-brand-600">
                          {formatINR(c.commission_paise)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </CardContent>
      </Card>

      {/* Roles & Admin Users */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Shield className="h-5 w-5 text-brand-500" />
              RBAC Roles
            </CardTitle>
          </CardHeader>
          <CardContent className="divide-y divide-surface-border">
            {(rolesQuery.data ?? []).map((r) => (
              <div key={r.id} className="py-3 first:pt-0 last:pb-0">
                <p className="text-sm font-semibold text-text-primary">
                  {r.name}
                </p>
                {r.description && (
                  <p className="text-xs text-text-secondary">{r.description}</p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Admin Users</CardTitle>
          </CardHeader>
          <CardContent className="divide-y divide-surface-border">
            {(usersQuery.data ?? []).map((u) => (
              <div
                key={u.id}
                className="flex items-center justify-between py-3 first:pt-0 last:pb-0"
              >
                <div>
                  <p className="text-sm font-semibold text-text-primary">
                    {u.full_name || u.email || u.mobile_number}
                  </p>
                  <p className="text-xs text-text-muted">
                    {u.email || u.mobile_number}
                  </p>
                </div>
                <Badge variant={u.is_active ? "success" : "default"}>
                  {u.is_active ? "Active" : "Inactive"}
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Admin Activity Audit Trail */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <History className="h-5 w-5 text-brand-500" />
            Recent Admin Activity Logs
          </CardTitle>
        </CardHeader>
        <CardContent className="divide-y divide-surface-border">
          {(logsQuery.data ?? []).map((log) => (
            <div
              key={log.id}
              className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs first:pt-0 last:pb-0"
            >
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <Badge variant="default">{log.action_type}</Badge>
                  <span className="font-semibold text-text-primary">
                    {log.description}
                  </span>
                </div>
                {log.admin_name && (
                  <p className="text-text-muted">By: {log.admin_name}</p>
                )}
              </div>
              <span className="text-text-muted">
                {new Date(log.created_at).toLocaleString("en-IN")}
              </span>
            </div>
          ))}
          {(logsQuery.data ?? []).length === 0 && (
            <p className="py-6 text-center text-sm text-text-muted">
              No admin activity logged yet.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
