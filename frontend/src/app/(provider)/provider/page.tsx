"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CalendarCheck2,
  Car,
  CheckCircle2,
  Clock,
  IndianRupee,
  Plus,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  formatDateTimeLocal,
  getRentalBookingStatusMeta,
} from "@/components/rental/rental-helpers";
import { useProviderDashboard } from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";

export default function ProviderDashboardPage() {
  const { data, isLoading } = useProviderDashboard();

  if (isLoading || !data) {
    return (
      <div className="flex min-h-[300px] items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  const { provider, metrics, recent_bookings } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">{provider.business_name}</h1>
          <p className="text-sm text-text-secondary">
            Manage your vehicles, availability calendar, and customer booking requests.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/provider/vehicles/new"
            className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-brand-500 px-4 text-sm font-semibold text-white hover:bg-brand-600"
          >
            <Plus className="h-4 w-4" />
            Add New Car
          </Link>
          <Link
            href="/provider/bookings"
            className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-surface-border bg-surface-primary px-4 text-sm font-semibold text-text-primary hover:bg-surface-secondary"
          >
            <CalendarCheck2 className="h-4 w-4" />
            Manage Bookings
          </Link>
        </div>
      </div>

      {metrics.driver_conflict_count > 0 && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
          <div>
            <strong>{metrics.driver_conflict_count} Confirmed With-Driver Booking(s) Flagged:</strong>{" "}
            You disabled driver availability on a vehicle with existing active chauffeur bookings.
            Please review these bookings under{" "}
            <Link href="/provider/bookings" className="font-semibold underline">
              Bookings
            </Link>{" "}
            to arrange fulfillment or resolve with the customer.
          </div>
        </div>
      )}

      {/* KPI Metrics Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-text-muted">Fleet Vehicles</p>
              <p className="mt-1 text-2xl font-extrabold text-text-primary">
                {metrics.total_vehicles}
              </p>
              <p className="mt-0.5 text-xs text-text-secondary">
                {metrics.published_vehicles} live · {metrics.draft_vehicles} draft
              </p>
            </div>
            <div className="rounded-xl bg-brand-100 p-3 text-brand-600">
              <Car className="h-6 w-6" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-text-muted">Pending Requests</p>
              <p className="mt-1 text-2xl font-extrabold text-amber-600">
                {metrics.pending_bookings}
              </p>
              <p className="mt-0.5 text-xs text-text-secondary">
                {metrics.confirmed_bookings} confirmed upcoming
              </p>
            </div>
            <div className="rounded-xl bg-amber-100 p-3 text-amber-700">
              <Clock className="h-6 w-6" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-text-muted">Active / Completed</p>
              <p className="mt-1 text-2xl font-extrabold text-emerald-700">
                {metrics.active_rentals + metrics.completed_bookings}
              </p>
              <p className="mt-0.5 text-xs text-text-secondary">
                {metrics.active_rentals} currently out · {metrics.completed_bookings} done
              </p>
            </div>
            <div className="rounded-xl bg-emerald-100 p-3 text-emerald-700">
              <CheckCircle2 className="h-6 w-6" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-text-muted">Net Provider Earnings</p>
              <p className="mt-1 text-2xl font-extrabold text-text-primary">
                {formatINR(metrics.provider_net_revenue_paise)}
              </p>
              <p className="mt-0.5 text-xs text-text-secondary">
                Gross: {formatINR(metrics.gross_rental_revenue_paise)}
              </p>
            </div>
            <div className="rounded-xl bg-blue-100 p-3 text-blue-700">
              <IndianRupee className="h-6 w-6" />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Recent Bookings */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base">Recent Booking Requests & Activity</CardTitle>
          <Link href="/provider/bookings" className="text-xs font-semibold text-brand-600 hover:underline">
            View all bookings →
          </Link>
        </CardHeader>
        <CardContent>
          {recent_bookings.length === 0 ? (
            <p className="py-6 text-center text-sm text-text-muted">
              No bookings received yet. Publish a vehicle with photos and clear pricing to go live on{" "}
              <Link href="/cars" className="text-brand-600 underline">
                /cars
              </Link>
              .
            </p>
          ) : (
            <div className="space-y-3">
              {recent_bookings.map((b) => {
                const meta = getRentalBookingStatusMeta(b.status);
                return (
                  <div
                    key={b.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-surface-border p-3.5 text-sm"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold">{b.booking_code}</span>
                        <Badge variant={meta.variant}>{meta.label}</Badge>
                        {b.with_driver && <Badge variant="brand">With Driver</Badge>}
                      </div>
                      <p className="font-semibold text-text-primary">
                        {b.vehicle_summary?.title || "Vehicle"} — {b.customer_name || "Customer"}
                      </p>
                      <p className="text-xs text-text-secondary">
                        {formatDateTimeLocal(b.start_at)} → {formatDateTimeLocal(b.end_at)}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-bold text-text-primary">
                        {formatINR(b.total_rental_paise)}
                      </p>
                      <p className="text-xs text-text-muted">
                        Deposit: {formatINR(b.security_deposit_paise)}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
