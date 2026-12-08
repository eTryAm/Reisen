"use client";

import * as React from "react";
import { Eye, EyeOff, Gavel, Settings, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  resolveRentalMediaUrl,
  useAdminRentalBookings,
  useAdminRentalDisputes,
  useAdminRentalSettings,
  useAdminRentalVehicles,
} from "@/hooks/useRentals";
import {
  formatDateTimeLocal,
  getRentalBookingStatusMeta,
} from "./rental-helpers";
import { formatINR } from "@/lib/utils";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "@/components/ui/Toast";

export function AdminRentalsVehiclesTab() {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = React.useState("");
  const { data: vehicles = [] } = useAdminRentalVehicles(
    undefined,
    statusFilter || undefined
  );

  const moderateVehicle = async (
    vehicleId: string,
    action: "approve" | "reject" | "flag" | "suspend" | "unsuspend"
  ) => {
    const note =
      action === "reject" || action === "flag" || action === "suspend"
        ? window.prompt(`Moderation note for ${action}:`, "Reviewed by Reisen Admin") || ""
        : undefined;
    try {
      await apiClient.post(`/admin/rentals/vehicles/${vehicleId}/moderate`, {
        action,
        note: note || undefined,
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success(`Vehicle action applied: ${action}`);
    } catch (err) {
      toast.error("Moderation failed", extractApiErrorMessage(err));
    }
  };

  const toggleImageHidden = async (vehicleId: string, imageId: string, hide: boolean) => {
    try {
      await apiClient.post(
        `/admin/rentals/vehicles/${vehicleId}/images/${imageId}/moderate`,
        {
          is_hidden: hide,
          note: hide ? "Hidden by moderation" : "Restored by moderation",
        }
      );
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success(hide ? "Photo hidden from public listing" : "Photo restored");
    } catch (err) {
      toast.error("Photo moderation failed", extractApiErrorMessage(err));
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-bold text-text-primary">
          Marketplace Fleet & Image Moderation ({vehicles.length})
        </h2>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          <option value="">All Vehicle Statuses</option>
          <option value="published">Published</option>
          <option value="draft">Draft</option>
          <option value="paused">Paused</option>
          <option value="suspended">Suspended</option>
        </select>
      </div>

      {vehicles.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-text-muted">
            No vehicles found.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {vehicles.map((v) => (
            <Card key={v.id}>
              <CardContent className="p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-surface-border pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={v.status === "published" ? "success" : "warning"}>
                        {v.status}
                      </Badge>
                      <Badge
                        variant={
                          v.moderation_status === "approved"
                            ? "info"
                            : v.moderation_status === "rejected"
                            ? "error"
                            : "default"
                        }
                      >
                        Moderation: {v.moderation_status}
                      </Badge>
                    </div>
                    <h3 className="mt-1 text-base font-bold text-text-primary">{v.title}</h3>
                    <p className="text-xs text-text-secondary">
                      Partner: <strong>{v.provider?.business_name}</strong> · {v.city_name} ·{" "}
                      Plate: {v.registration_number || v.registration_masked || "—"} ·{" "}
                      {formatINR(v.pricing?.daily_rate_paise ?? 0)}/day
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => moderateVehicle(v.id, "approve")}
                    >
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => moderateVehicle(v.id, "flag")}
                    >
                      Flag
                    </Button>
                    {v.status === "suspended" ? (
                      <Button size="sm" onClick={() => moderateVehicle(v.id, "unsuspend")}>
                        Unsuspend
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={() => moderateVehicle(v.id, "suspend")}
                      >
                        Suspend Car
                      </Button>
                    )}
                  </div>
                </div>

                {v.images.length > 0 && (
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-6">
                    {v.images.map((img) => {
                      const thumb = resolveRentalMediaUrl(img.thumb_url || img.url);
                      return (
                        <div
                          key={img.id}
                          className="relative overflow-hidden rounded-lg border border-surface-border"
                        >
                          {thumb && (
                            /* eslint-disable-next-line @next/next/no-img-element */
                            <img
                              src={thumb}
                              alt={img.file_name}
                              className={`h-20 w-full object-cover ${
                                img.is_hidden_by_admin ? "opacity-35 grayscale" : ""
                              }`}
                            />
                          )}
                          <button
                            type="button"
                            onClick={() =>
                              toggleImageHidden(v.id, img.id, !img.is_hidden_by_admin)
                            }
                            className="absolute bottom-1 right-1 inline-flex items-center gap-1 rounded bg-black/75 px-2 py-0.5 text-[10px] font-medium text-white"
                          >
                            {img.is_hidden_by_admin ? (
                              <>
                                <Eye className="h-3 w-3" /> Unhide
                              </>
                            ) : (
                              <>
                                <EyeOff className="h-3 w-3" /> Hide
                              </>
                            )}
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function AdminRentalsBookingsTab() {
  const queryClient = useQueryClient();
  const [bookingStatus, setBookingStatus] = React.useState("");
  const { data: bookings = [] } = useAdminRentalBookings(bookingStatus || undefined);
  const { data: disputes = [] } = useAdminRentalDisputes();

  const overrideBooking = async (
    bookingId: string,
    target: "confirmed" | "cancelled" | "completed" | "disputed"
  ) => {
    const reason = window.prompt(`Admin reason for setting ${target}:`, "Admin override");
    if (!reason) return;
    try {
      await apiClient.post(
        `/admin/rentals/bookings/${bookingId}/status?target_status=${target}`,
        { reason }
      );
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success(`Booking status set to ${target}`);
    } catch (err) {
      toast.error("Override failed", extractApiErrorMessage(err));
    }
  };

  const resolveDispute = async (
    disputeId: string,
    status: "under_review" | "resolved" | "closed"
  ) => {
    const notes = window.prompt(
      `Resolution notes (${status}):`,
      "Reviewed booking snapshot and settled with partner."
    );
    if (!notes || notes.trim().length < 3) return;
    try {
      await apiClient.post(`/admin/rentals/disputes/${disputeId}/resolve`, {
        status,
        resolution_notes: notes.trim(),
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success(`Dispute marked ${status}`);
    } catch (err) {
      toast.error("Could not update dispute", extractApiErrorMessage(err));
    }
  };

  return (
    <div className="space-y-8">
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-text-primary">
            Marketplace Bookings ({bookings.length})
          </h2>
          <select
            value={bookingStatus}
            onChange={(e) => setBookingStatus(e.target.value)}
            className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="booking_requested">Requested</option>
            <option value="confirmed">Confirmed</option>
            <option value="rental_active">Active</option>
            <option value="completed">Completed</option>
            <option value="disputed">Disputed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>

        <div className="space-y-3">
          {bookings.map((b) => {
            const meta = getRentalBookingStatusMeta(b.status);
            return (
              <Card key={b.id}>
                <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-text-primary">
                        {b.booking_code}
                      </span>
                      <Badge variant={meta.variant}>{meta.label}</Badge>
                      {b.with_driver && <Badge variant="brand">With Driver</Badge>}
                    </div>
                    <p className="text-sm font-semibold text-text-primary">
                      {b.vehicle_summary?.title} · Partner: {b.provider_summary?.business_name}
                    </p>
                    <p className="text-text-secondary">
                      Customer: {b.customer_name} ({b.customer_phone}) ·{" "}
                      {formatDateTimeLocal(b.start_at)} → {formatDateTimeLocal(b.end_at)}
                    </p>
                  </div>

                  <div className="flex flex-col items-end gap-2">
                    <div className="text-right">
                      <p className="text-sm font-bold">{formatINR(b.total_rental_paise)}</p>
                      <p className="text-text-muted">
                        Commission: {formatINR(b.platform_commission_paise)} · Deposit:{" "}
                        {formatINR(b.security_deposit_paise)}
                      </p>
                    </div>
                    <div className="flex gap-1.5">
                      {b.status !== "cancelled" && b.status !== "completed" && (
                        <>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => overrideBooking(b.id, "disputed")}
                          >
                            Flag Dispute
                          </Button>
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => overrideBooking(b.id, "cancelled")}
                          >
                            Cancel
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      <section className="space-y-4 border-t border-surface-border pt-6">
        <h2 className="text-lg font-bold text-text-primary flex items-center gap-2">
          <Gavel className="h-5 w-5 text-brand-500" />
          Customer & Partner Disputes ({disputes.length})
        </h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {disputes.map((d) => (
            <Card key={d.id}>
              <CardContent className="p-4 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-text-primary">{d.dispute_code}</span>
                  <Badge variant={d.status === "resolved" ? "success" : "warning"}>
                    {d.status.replace(/_/g, " ")}
                  </Badge>
                </div>
                <p className="text-sm font-semibold text-text-primary flex items-center gap-1.5">
                  <ShieldAlert className="h-4 w-4 text-amber-600" />
                  {d.subject}
                </p>
                <p className="text-text-secondary">{d.description}</p>
                {d.resolution_notes && (
                  <p className="rounded bg-emerald-50 p-2 text-emerald-900">
                    <strong>Resolution:</strong> {d.resolution_notes}
                  </p>
                )}
                {d.status !== "closed" && (
                  <div className="flex gap-2 pt-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => resolveDispute(d.id, "under_review")}
                    >
                      Under Review
                    </Button>
                    <Button size="sm" onClick={() => resolveDispute(d.id, "resolved")}>
                      Mark Resolved
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}

export function AdminRentalsSettingsTab() {
  const queryClient = useQueryClient();
  const { data: settings } = useAdminRentalSettings();

  const [enabled, setEnabled] = React.useState(true);
  const [commission, setCommission] = React.useState("10");
  const [requireMod, setRequireMod] = React.useState(false);
  const [maxImages, setMaxImages] = React.useState("10");
  const [maxMb, setMaxMb] = React.useState("5");
  const [inviteTtlHours, setInviteTtlHours] = React.useState("48");
  const [minHours, setMinHours] = React.useState("1");
  const [maxDays, setMaxDays] = React.useState("60");
  const [defaultPolicy, setDefaultPolicy] = React.useState("");
  const [saving, setSaving] = React.useState(false);

  React.useEffect(() => {
    if (!settings) return;
    setEnabled(settings.is_marketplace_enabled);
    setCommission(String(settings.default_commission_percent));
    setRequireMod(settings.require_vehicle_moderation);
    setMaxImages(String(settings.max_images_per_vehicle));
    setMaxMb(String(settings.max_image_size_mb));
    setInviteTtlHours(String(settings.activation_link_ttl_hours));
    setMinHours(String(settings.min_rental_hours));
    setMaxDays(String(settings.max_rental_days));
    setDefaultPolicy(settings.default_cancellation_policy || "");
  }, [settings]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiClient.put("/admin/rentals/settings", {
        is_marketplace_enabled: enabled,
        default_commission_percent: Number(commission),
        require_vehicle_moderation: requireMod,
        max_images_per_vehicle: Number(maxImages),
        max_image_size_mb: Number(maxMb),
        activation_link_ttl_hours: Number(inviteTtlHours),
        min_rental_hours: Number(minHours),
        max_rental_days: Number(maxDays),
        default_cancellation_policy: defaultPolicy.trim(),
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success("Marketplace governance policies saved");
    } catch (err) {
      toast.error("Save failed", extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card className="max-w-3xl">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Settings className="h-5 w-5 text-brand-500" />
          Rent a Car Global Policies & Controls
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSave} className="space-y-4">
          <div className="flex flex-wrap gap-6 text-sm">
            <label className="flex cursor-pointer items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-surface-border text-brand-500"
              />
              <span>Rent a Car Marketplace Enabled</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={requireMod}
                onChange={(e) => setRequireMod(e.target.checked)}
                className="h-4 w-4 rounded border-surface-border text-brand-500"
              />
              <span>Require Admin Pre-Approval Before New Listings Go Live</span>
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Input
              label="Default Commission (%)"
              type="number"
              step="0.5"
              min={0}
              max={50}
              value={commission}
              onChange={(e) => setCommission(e.target.value)}
            />
            <Input
              label="Activation Link TTL (Hours)"
              type="number"
              min={1}
              max={336}
              value={inviteTtlHours}
              onChange={(e) => setInviteTtlHours(e.target.value)}
            />
            <Input
              label="Max Photos Per Car"
              type="number"
              min={1}
              max={30}
              value={maxImages}
              onChange={(e) => setMaxImages(e.target.value)}
            />
            <Input
              label="Max Photo Size (MB)"
              type="number"
              min={1}
              max={20}
              value={maxMb}
              onChange={(e) => setMaxMb(e.target.value)}
            />
            <Input
              label="Min Rental Hours"
              type="number"
              min={1}
              max={72}
              value={minHours}
              onChange={(e) => setMinHours(e.target.value)}
            />
            <Input
              label="Max Rental Days"
              type="number"
              min={1}
              max={365}
              value={maxDays}
              onChange={(e) => setMaxDays(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Default Marketplace Cancellation Policy
            </label>
            <textarea
              rows={3}
              required
              minLength={10}
              value={defaultPolicy}
              onChange={(e) => setDefaultPolicy(e.target.value)}
              className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
            />
          </div>

          <div className="flex justify-end">
            <Button type="submit" isLoading={saving}>
              Save Marketplace Policies
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
