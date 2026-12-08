"use client";

import * as React from "react";
import Link from "next/link";
import { Car, Edit, Pause, Play, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { RENTAL_CATEGORY_LABELS } from "@/components/rental/rental-helpers";
import {
  resolveRentalMediaUrl,
  useDeleteProviderVehicle,
  useProviderVehicles,
  useToggleProviderVehicleStatus,
} from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";

export default function ProviderVehiclesPage() {
  const { data: vehicles = [], isLoading } = useProviderVehicles();
  const statusMut = useToggleProviderVehicleStatus();
  const deleteMut = useDeleteProviderVehicle();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">My Fleet Vehicles</h1>
          <p className="text-sm text-text-secondary">
            Add cars, upload multiple photos, configure dynamic pricing, and toggle availability.
          </p>
        </div>
        <Link
          href="/provider/vehicles/new"
          className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-brand-500 px-4 text-sm font-semibold text-white hover:bg-brand-600"
        >
          <Plus className="h-4 w-4" />
          Add New Car
        </Link>
      </div>

      {isLoading ? (
        <div className="flex min-h-[240px] items-center justify-center rounded-2xl border border-surface-border bg-surface-primary">
          <LoadingSpinner size="lg" />
        </div>
      ) : vehicles.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center space-y-3">
            <Car className="mx-auto h-12 w-12 text-text-muted opacity-50" />
            <h2 className="text-lg font-bold text-text-primary">Your fleet is empty</h2>
            <p className="mx-auto max-w-md text-sm text-text-secondary">
              Create your first vehicle listing with daily/hourly pricing, optional chauffeur
              charges, and multi-angle photos.
            </p>
            <div className="pt-2">
              <Link
                href="/provider/vehicles/new"
                className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-brand-500 px-5 text-sm font-semibold text-white hover:bg-brand-600"
              >
                <Plus className="h-4 w-4" />
                Add First Vehicle
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {vehicles.map((v) => {
            const thumb = resolveRentalMediaUrl(v.cover_thumb_url || v.cover_image_url);
            return (
              <Card key={v.id} className="overflow-hidden">
                <CardContent className="p-4 sm:p-5 space-y-4">
                  <div className="flex gap-4">
                    <div className="h-24 w-32 shrink-0 overflow-hidden rounded-xl bg-surface-secondary">
                      {thumb ? (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={thumb}
                          alt={v.title}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center text-text-muted">
                          <Car className="h-8 w-8 opacity-40" />
                        </div>
                      )}
                    </div>

                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant={
                            v.status === "published"
                              ? "success"
                              : v.status === "suspended"
                              ? "error"
                              : "warning"
                          }
                        >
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
                      <h2 className="truncate font-bold text-text-primary">{v.title}</h2>
                      <p className="text-xs text-text-secondary">
                        {RENTAL_CATEGORY_LABELS[v.vehicle_category] || v.vehicle_category} ·{" "}
                        {v.transmission} · {v.fuel_type} · {v.seating_capacity} seats
                      </p>
                      <p className="text-sm font-bold text-text-primary">
                        {formatINR(v.pricing?.daily_rate_paise ?? 0)} / day{" "}
                        <span className="text-xs font-normal text-text-muted">
                          (Deposit {formatINR(v.pricing?.security_deposit_paise ?? 0)})
                        </span>
                      </p>
                    </div>
                  </div>

                  {v.moderation_note && (
                    <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      <strong>Admin Note:</strong> {v.moderation_note}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-surface-border pt-3">
                    <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-text-primary">
                      <input
                        type="checkbox"
                        checked={v.is_available_toggle}
                        disabled={statusMut.isPending}
                        onChange={(e) =>
                          statusMut.mutate({
                            vehicleId: v.id,
                            is_available_toggle: e.target.checked,
                          })
                        }
                        className="h-4 w-4 rounded border-surface-border text-brand-500"
                      />
                      <span>Available for Search</span>
                    </label>

                    <div className="flex flex-wrap gap-2">
                      {v.status !== "suspended" && (
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={statusMut.isPending}
                          leftIcon={
                            v.status === "published" ? (
                              <Pause className="h-3.5 w-3.5" />
                            ) : (
                              <Play className="h-3.5 w-3.5" />
                            )
                          }
                          onClick={() =>
                            statusMut.mutate({
                              vehicleId: v.id,
                              status: v.status === "published" ? "paused" : "published",
                            })
                          }
                        >
                          {v.status === "published" ? "Pause" : "Publish"}
                        </Button>
                      )}

                      <Link
                        href={`/provider/vehicles/${v.id}`}
                        className="inline-flex h-8 items-center gap-1 rounded-lg bg-slate-900 px-3 text-xs font-semibold text-white hover:bg-slate-800"
                      >
                        <Edit className="h-3.5 w-3.5" />
                        Edit, Photos & Calendar
                      </Link>

                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-red-600 hover:bg-red-50"
                        onClick={() => {
                          if (
                            window.confirm(
                              `Delete or archive "${v.title}"? Vehicles with booking history will be archived.`
                            )
                          ) {
                            deleteMut.mutate(v.id);
                          }
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
