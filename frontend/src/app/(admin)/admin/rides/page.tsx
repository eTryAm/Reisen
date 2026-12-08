"use client";

import * as React from "react";
import {
  Activity,
  AlertTriangle,
  Bike,
  Clock,
  Eye,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { StatusBadge } from "@/components/shared/StatusBadge";
import {
  extractApiErrorMessage,
  useAdminAllRides,
  useAdminDashboardStats,
  useAdminLiveRides,
} from "@/hooks/useAdmin";
import { useAdminCancelRide } from "@/hooks/usePlatform";
import { useAdminVehicleCategories } from "@/hooks/useVehicleCategories";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { Ride } from "@/types";
import { cn, formatINR } from "@/lib/utils";

export default function AdminLiveRidesPage() {
  const selectedCityId = useAdminScopeStore((s) => s.selectedCityId);
  const [feedMode, setFeedMode] = React.useState<"live" | "all">("live");
  const [categoryFilter, setCategoryFilter] = React.useState("all");
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [page, setPage] = React.useState(1);

  const categoriesQuery = useAdminVehicleCategories(selectedCityId || null);
  const liveQuery = useAdminLiveRides(
    selectedCityId || undefined,
    categoryFilter
  );
  const allRidesQuery = useAdminAllRides({
    cityId: selectedCityId || undefined,
    vehicleCategorySlug: categoryFilter,
    statusFilter,
    page,
    size: 20,
  });
  const statsQuery = useAdminDashboardStats(selectedCityId || undefined);
  const cancelRide = useAdminCancelRide();

  const [inspectRide, setInspectRide] = React.useState<Ride | null>(null);
  const [cancelTarget, setCancelTarget] = React.useState<Ride | null>(null);
  const [cancelReason, setCancelReason] = React.useState("");

  const activeQuery = feedMode === "live" ? liveQuery : allRidesQuery;
  const { data, isLoading, isError, error, refetch, isFetching } = activeQuery;
  const rides = data?.items ?? [];
  const totalPages = Math.max(1, data?.pages ?? 1);
  const categories = categoriesQuery.data ?? [];

  const handleConfirmEmergencyCancel = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cancelTarget) return;
    await cancelRide.mutateAsync({
      rideOrRequestId: cancelTarget.request_id || cancelTarget.id,
      reason: cancelReason.trim() || "Emergency admin intervention",
    });
    setCancelTarget(null);
    setCancelReason("");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Ride Dispatch &amp; History
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Monitor live dispatches and historical rides filtered by city,
            status, and vehicle category (Bike, E-Rickshaw, etc.).
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={() => refetch()}
          isLoading={isFetching}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh Feed
        </Button>
      </div>

      {/* Filters & Feed Switch */}
      <Card>
        <CardContent className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setFeedMode("live");
                setPage(1);
              }}
              className={cn(
                "rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors",
                feedMode === "live"
                  ? "bg-brand-500 text-white"
                  : "bg-surface-secondary text-text-secondary hover:bg-surface-tertiary"
              )}
            >
              Live Dispatch ({liveQuery.data?.total ?? 0})
            </button>
            <button
              type="button"
              onClick={() => {
                setFeedMode("all");
                setPage(1);
              }}
              className={cn(
                "rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors",
                feedMode === "all"
                  ? "bg-brand-500 text-white"
                  : "bg-surface-secondary text-text-secondary hover:bg-surface-tertiary"
              )}
            >
              All Rides History
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setCategoryFilter("all");
                setPage(1);
              }}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-semibold transition-colors",
                categoryFilter === "all"
                  ? "border-brand-500 bg-brand-50 text-brand-700"
                  : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
              )}
            >
              All Vehicles
            </button>
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => {
                  setCategoryFilter(cat.slug);
                  setPage(1);
                }}
                className={cn(
                  "rounded-full border px-3 py-1 text-xs font-semibold transition-colors",
                  categoryFilter === cat.slug
                    ? "border-brand-500 bg-brand-50 text-brand-700"
                    : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
                )}
              >
                {cat.display_name}
              </button>
            ))}
            {feedMode === "all" && (
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by ride status"
                className="h-8 rounded-lg border border-surface-border bg-surface-primary px-2.5 text-xs focus-ring"
              >
                <option value="all">All Statuses</option>
                <option value="active">Active</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled / Expired</option>
              </select>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Summary Bar */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="flex items-center gap-3 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-text-secondary">
                {feedMode === "live" ? "Active Rides" : "Matching Rides"}
              </p>
              <p className="text-xl font-bold text-text-primary">
                {data?.total ?? rides.length}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-3 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-status-info">
              <Clock className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-text-secondary">
                Pending Requests
              </p>
              <p className="text-xl font-bold text-text-primary">
                {rides.filter((r) => r.status === "SEARCHING_CAPTAIN").length}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-3 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-green-50 text-status-success">
              <Bike className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-text-secondary">
                Available Captains
              </p>
              <p className="text-xl font-bold text-text-primary">
                {statsQuery.data?.available_captains_count ?? 0}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      {isError && (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex items-center justify-between gap-3 p-4 text-sm text-red-900">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-status-error shrink-0" />
              <span>
                {extractApiErrorMessage(error, "Could not load rides.")}
              </span>
            </div>
            <Button size="sm" variant="outline" onClick={() => refetch()}>
              Retry
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Rides Table */}
      <Card>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                <tr>
                  <th className="px-5 py-3.5 font-semibold">Ride ID</th>
                  <th className="px-5 py-3.5 font-semibold">Category</th>
                  <th className="px-5 py-3.5 font-semibold">Passenger</th>
                  <th className="px-5 py-3.5 font-semibold">Captain</th>
                  <th className="px-5 py-3.5 font-semibold">Status</th>
                  <th className="px-5 py-3.5 font-semibold">City</th>
                  <th className="px-5 py-3.5 font-semibold">Fare</th>
                  <th className="px-5 py-3.5 text-right font-semibold">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {isLoading ? (
                  <tr>
                    <td
                      colSpan={8}
                      className="px-5 py-10 text-center text-text-muted"
                    >
                      Loading rides...
                    </td>
                  </tr>
                ) : rides.length === 0 ? (
                  <tr>
                    <td
                      colSpan={8}
                      className="px-5 py-10 text-center text-text-muted"
                    >
                      No rides match the selected filters.
                    </td>
                  </tr>
                ) : (
                  rides.map((ride) => (
                    <tr
                      key={ride.id}
                      className="hover:bg-surface-secondary/60"
                    >
                      <td className="px-5 py-4 font-mono text-xs font-semibold text-text-primary">
                        {ride.id.slice(0, 8)}
                      </td>
                      <td className="px-5 py-4">
                        <Badge variant="brand">
                          {ride.vehicle_category_name || "Bike"}
                        </Badge>
                      </td>
                      <td className="px-5 py-4 font-medium text-text-primary">
                        {ride.passenger_name ?? ride.passenger_id.slice(0, 8)}
                      </td>
                      <td className="px-5 py-4 text-text-secondary">
                        {ride.captain_name ?? (
                          <span className="italic text-status-info">
                            Searching
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-4">
                        <StatusBadge status={ride.status} />
                      </td>
                      <td className="px-5 py-4 text-text-secondary">
                        {ride.city_name ?? "—"}
                      </td>
                      <td className="px-5 py-4 font-medium">
                        {formatINR(ride.final_fare_paise || 0)}
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center justify-end gap-1.5">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setInspectRide(ride)}
                            leftIcon={<Eye className="h-3.5 w-3.5" />}
                          >
                            Inspect
                          </Button>
                          {feedMode === "live" && (
                            <Button
                              size="sm"
                              variant="outline"
                              className="border-red-200 text-status-error hover:bg-red-50"
                              onClick={() => setCancelTarget(ride)}
                              leftIcon={<XCircle className="h-3.5 w-3.5" />}
                            >
                              Emergency Cancel
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {feedMode === "all" && totalPages > 1 && (
        <div className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-primary px-4 py-3 text-xs text-text-secondary">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      {/* Inspect Modal */}
      <Modal
        open={!!inspectRide}
        onOpenChange={(open) => !open && setInspectRide(null)}
        title={`Inspect Ride ${inspectRide?.id.slice(0, 8) || ""}`}
        description={inspectRide?.city_name || undefined}
      >
        {inspectRide && (
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <StatusBadge status={inspectRide.status} />
                <Badge variant="brand">
                  {inspectRide.vehicle_category_name || "Bike"}
                </Badge>
              </div>
              <span className="font-bold text-brand-600">
                {formatINR(inspectRide.final_fare_paise || 0)}
              </span>
            </div>
            <div className="space-y-1.5 rounded-xl bg-surface-secondary p-4 text-xs">
              <p>
                <strong>Passenger:</strong>{" "}
                {inspectRide.passenger_name || inspectRide.passenger_id}
              </p>
              <p>
                <strong>Captain:</strong>{" "}
                {inspectRide.captain_name || "Not yet assigned"}
              </p>
              <p>
                <strong>Pickup:</strong> {inspectRide.pickup_address}
              </p>
              <p>
                <strong>Drop-off:</strong> {inspectRide.destination_address}
              </p>
              <p>
                <strong>Created:</strong>{" "}
                {new Date(inspectRide.created_at).toLocaleString("en-IN")}
              </p>
            </div>
          </div>
        )}
      </Modal>

      {/* Emergency Cancel Modal */}
      <Modal
        open={!!cancelTarget}
        onOpenChange={(open) => !open && setCancelTarget(null)}
        title="Emergency Ride Cancel"
        description="Cancel this active ride immediately as an administrator and release any assigned captain."
      >
        <form onSubmit={handleConfirmEmergencyCancel} className="space-y-4">
          <Input
            label="Intervention Reason"
            placeholder="Safety escalation / Dispatch stuck / Rider request"
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
            required
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCancelTarget(null)}
            >
              Back
            </Button>
            <Button
              type="submit"
              variant="destructive"
              isLoading={cancelRide.isPending}
            >
              Confirm Emergency Cancel
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
