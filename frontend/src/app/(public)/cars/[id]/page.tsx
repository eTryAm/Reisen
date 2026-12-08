"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  Building2,
  CalendarClock,
  CheckCircle2,
  Fuel,
  Gauge,
  Luggage,
  MapPin,
  Settings2,
  ShieldCheck,
  Snowflake,
  Users,
} from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { RentalImageGallery } from "@/components/rental/RentalImageGallery";
import { RentalBookingSidebar } from "@/components/rental/RentalBookingSidebar";
import {
  FUEL_LABELS,
  RENTAL_CATEGORY_LABELS,
  TRANSMISSION_LABELS,
  formatDateTimeLocal,
  formatDriverRateLabel,
} from "@/components/rental/rental-helpers";
import {
  resolveRentalMediaUrl,
  usePublicCarBookedWindows,
  usePublicRentalCar,
} from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";

function CarDetailContent() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const vehicleId = params?.id || "";

  const initialStartLocal = searchParams.get("start") || undefined;
  const initialEndLocal = searchParams.get("end") || undefined;

  const startIso = React.useMemo(() => {
    if (!initialStartLocal) return undefined;
    const d = new Date(initialStartLocal);
    return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
  }, [initialStartLocal]);

  const endIso = React.useMemo(() => {
    if (!initialEndLocal) return undefined;
    const d = new Date(initialEndLocal);
    return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
  }, [initialEndLocal]);

  const { data: vehicle, isLoading, isError } = usePublicRentalCar(vehicleId, startIso, endIso);
  const { data: bookedWindows = [] } = usePublicCarBookedWindows(vehicleId);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface-secondary">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (isError || !vehicle) {
    return (
      <div className="min-h-screen bg-surface-secondary p-6">
        <div className="page-container max-w-2xl rounded-2xl border border-surface-border bg-surface-primary p-8 text-center space-y-4">
          <h1 className="text-xl font-bold text-text-primary">Car listing unavailable</h1>
          <p className="text-sm text-text-secondary">
            This car listing may have been paused, archived, or is no longer public.
          </p>
          <Link
            href="/cars"
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-brand-500 px-5 text-sm font-semibold text-white hover:bg-brand-600"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Rent a Car
          </Link>
        </div>
      </div>
    );
  }

  const providerLogo = resolveRentalMediaUrl(vehicle.provider?.logo_url);

  return (
    <div className="min-h-screen bg-surface-secondary">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-surface-border bg-surface-primary/95 backdrop-blur">
        <div className="page-container flex h-16 items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link href="/cars" className="text-sm font-medium text-text-secondary hover:text-brand-600 inline-flex items-center gap-1.5">
              <ArrowLeft className="h-4 w-4" />
              All Cars
            </Link>
            <span className="text-surface-border">/</span>
            <Link href="/" className="hidden sm:inline-flex">
              <ReisenLogo size="sm" />
            </Link>
          </div>
          <Link
            href="/rentals"
            className="rounded-lg border border-surface-border px-3 py-1.5 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
          >
            My Rentals
          </Link>
        </div>
      </header>

      <main className="page-container py-6 sm:py-8">
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
          {/* Left Column: Gallery, Specs, Rates & Policies */}
          <div className="lg:col-span-7 xl:col-span-8 space-y-6">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="brand">
                  {RENTAL_CATEGORY_LABELS[vehicle.vehicle_category] || vehicle.vehicle_category}
                </Badge>
                {vehicle.provider?.is_verified && (
                  <Badge variant="success">
                    <CheckCircle2 className="h-3 w-3" />
                    Verified Partner
                  </Badge>
                )}
                {vehicle.driver_available && vehicle.supports_with_driver && (
                  <Badge variant="info">
                    Driver Option +{formatDriverRateLabel(vehicle.driver_charge_paise, vehicle.driver_charge_type)}
                  </Badge>
                )}
              </div>

              <h1 className="text-2xl font-extrabold text-text-primary sm:text-3xl">
                {vehicle.title}
              </h1>
              <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-text-secondary">
                <span>
                  {vehicle.manufacturer} {vehicle.model}
                  {vehicle.variant ? ` · ${vehicle.variant}` : ""}
                  {vehicle.model_year ? ` (${vehicle.model_year})` : ""}
                </span>
                {vehicle.registration_masked && (
                  <span className="font-mono text-xs rounded bg-surface-tertiary px-2 py-0.5">
                    Plate: {vehicle.registration_masked}
                  </span>
                )}
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-4 w-4 text-brand-500" />
                  {vehicle.city_name || "Service Hub"}
                </span>
              </p>
            </div>

            <RentalImageGallery images={vehicle.images || []} title={vehicle.title} />

            {/* Specifications Grid */}
            <Card>
              <CardHeader>
                <CardTitle>Vehicle Specifications</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                  <div className="flex items-center gap-3 rounded-xl bg-surface-secondary p-3">
                    <Users className="h-5 w-5 text-brand-500" />
                    <div>
                      <p className="text-[11px] text-text-muted">Seating</p>
                      <p className="text-sm font-semibold">{vehicle.seating_capacity} Passengers</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 rounded-xl bg-surface-secondary p-3">
                    <Settings2 className="h-5 w-5 text-brand-500" />
                    <div>
                      <p className="text-[11px] text-text-muted">Transmission</p>
                      <p className="text-sm font-semibold">
                        {TRANSMISSION_LABELS[vehicle.transmission] || vehicle.transmission}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 rounded-xl bg-surface-secondary p-3">
                    <Fuel className="h-5 w-5 text-brand-500" />
                    <div>
                      <p className="text-[11px] text-text-muted">Fuel</p>
                      <p className="text-sm font-semibold">
                        {FUEL_LABELS[vehicle.fuel_type] || vehicle.fuel_type}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 rounded-xl bg-surface-secondary p-3">
                    <Snowflake className="h-5 w-5 text-brand-500" />
                    <div>
                      <p className="text-[11px] text-text-muted">Climate Control</p>
                      <p className="text-sm font-semibold">{vehicle.has_ac ? "AC Equipped" : "Non-AC"}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 rounded-xl bg-surface-secondary p-3">
                    <Gauge className="h-5 w-5 text-brand-500" />
                    <div>
                      <p className="text-[11px] text-text-muted">Mileage Info</p>
                      <p className="text-sm font-semibold">{vehicle.mileage_info || "Standard"}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 rounded-xl bg-surface-secondary p-3">
                    <Luggage className="h-5 w-5 text-brand-500" />
                    <div>
                      <p className="text-[11px] text-text-muted">Luggage</p>
                      <p className="text-sm font-semibold">{vehicle.luggage_capacity || "2 Bags"}</p>
                    </div>
                  </div>
                </div>
                {vehicle.description && (
                  <p className="mt-4 text-sm leading-relaxed text-text-secondary">
                    {vehicle.description}
                  </p>
                )}
              </CardContent>
            </Card>

            {/* Transparent Rate Plan & Security Deposit */}
            {vehicle.pricing && (
              <Card>
                <CardHeader>
                  <CardTitle>Transparent Pricing & Terms</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4 text-sm">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-xl border border-surface-border p-3">
                      <p className="text-xs text-text-muted">Daily Rate</p>
                      <p className="text-base font-bold">{formatINR(vehicle.pricing.daily_rate_paise)}</p>
                    </div>
                    {vehicle.pricing.hourly_rate_paise && (
                      <div className="rounded-xl border border-surface-border p-3">
                        <p className="text-xs text-text-muted">Hourly Rate</p>
                        <p className="text-base font-bold">
                          {formatINR(vehicle.pricing.hourly_rate_paise)}
                        </p>
                      </div>
                    )}
                    {vehicle.pricing.weekly_rate_paise && (
                      <div className="rounded-xl border border-surface-border p-3">
                        <p className="text-xs text-text-muted">Weekly Rate</p>
                        <p className="text-base font-bold">
                          {formatINR(vehicle.pricing.weekly_rate_paise)}
                        </p>
                      </div>
                    )}
                    {vehicle.pricing.weekend_rate_paise && (
                      <div className="rounded-xl border border-surface-border p-3">
                        <p className="text-xs text-text-muted">Weekend Rate</p>
                        <p className="text-base font-bold">
                          {formatINR(vehicle.pricing.weekend_rate_paise)}
                        </p>
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 rounded-xl bg-surface-secondary p-4 text-xs">
                    <div>
                      <p className="font-semibold text-text-primary flex items-center gap-1.5">
                        <ShieldCheck className="h-4 w-4 text-emerald-600" />
                        Refundable Security Deposit
                      </p>
                      <p className="mt-1 text-text-secondary">
                        <strong>{formatINR(vehicle.pricing.security_deposit_paise)}</strong>{" "}
                        (separate from rental fare; refunded after clean handover & vehicle return)
                      </p>
                    </div>
                    <div>
                      <p className="font-semibold text-text-primary">Kilometre Allowance</p>
                      <p className="mt-1 text-text-secondary">
                        {vehicle.pricing.included_km_per_day
                          ? `${vehicle.pricing.included_km_per_day} km/day included`
                          : "Unlimited / As per terms"}{" "}
                        {vehicle.pricing.extra_km_charge_paise > 0
                          ? `· Extra km ${formatINR(vehicle.pricing.extra_km_charge_paise)}/km`
                          : ""}
                      </p>
                    </div>
                  </div>

                  <div className="space-y-2 text-xs text-text-secondary">
                    <p>
                      <strong>Pickup Hub:</strong> {vehicle.pickup_location_address}
                    </p>
                    {vehicle.pickup_drop_instructions && (
                      <p>
                        <strong>Handover Instructions:</strong> {vehicle.pickup_drop_instructions}
                      </p>
                    )}
                    {(vehicle.cancellation_policy || vehicle.provider?.cancellation_policy) && (
                      <p>
                        <strong>Cancellation Policy:</strong>{" "}
                        {vehicle.cancellation_policy || vehicle.provider?.cancellation_policy}
                      </p>
                    )}
                    {vehicle.rental_terms && (
                      <p>
                        <strong>Rental Terms:</strong> {vehicle.rental_terms}
                      </p>
                    )}
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Existing Booked / Blocked Windows */}
            {bookedWindows.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <CalendarClock className="h-4 w-4 text-brand-500" />
                    Currently Reserved / Blocked Dates
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {bookedWindows.slice(0, 8).map((w, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded-lg border border-surface-border bg-surface-secondary px-3 py-2 text-xs"
                      >
                        <span className="text-text-primary">
                          {formatDateTimeLocal(w.start_at)} → {formatDateTimeLocal(w.end_at)}
                        </span>
                        <Badge variant={w.type === "reserved" ? "warning" : "default"}>
                          {w.type === "reserved" ? "Reserved" : "Blocked"}
                        </Badge>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Provider Card */}
            {vehicle.provider && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Building2 className="h-4 w-4 text-brand-500" />
                    Operated By
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-3">
                    {providerLogo ? (
                      /* eslint-disable-next-line @next/next/no-img-element */
                      <img
                        src={providerLogo}
                        alt={vehicle.provider.business_name}
                        className="h-12 w-12 rounded-xl border border-surface-border object-cover"
                      />
                    ) : (
                      <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-100 font-bold text-brand-700">
                        {vehicle.provider.business_name.slice(0, 2).toUpperCase()}
                      </div>
                    )}
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-bold text-text-primary">
                          {vehicle.provider.business_name}
                        </p>
                        {vehicle.provider.is_verified && (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        )}
                      </div>
                      <p className="text-xs capitalize text-text-secondary">
                        {vehicle.provider.business_type.replace(/_/g, " ")}
                        {vehicle.provider.primary_city_name
                          ? ` · ${vehicle.provider.primary_city_name}`
                          : ""}
                      </p>
                    </div>
                  </div>
                  {vehicle.provider.pickup_drop_policy && (
                    <p className="max-w-md text-xs text-text-secondary">
                      {vehicle.provider.pickup_drop_policy}
                    </p>
                  )}
                </CardContent>
              </Card>
            )}
          </div>

          {/* Right Column: Sticky Booking Widget */}
          <div className="lg:col-span-5 xl:col-span-4">
            <div className="lg:sticky lg:top-20">
              <RentalBookingSidebar
                vehicle={vehicle}
                initialStartLocal={initialStartLocal}
                initialEndLocal={initialEndLocal}
              />
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

export default function CarDetailPage() {
  return (
    <React.Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-surface-secondary">
          <LoadingSpinner size="lg" />
        </div>
      }
    >
      <CarDetailContent />
    </React.Suspense>
  );
}
