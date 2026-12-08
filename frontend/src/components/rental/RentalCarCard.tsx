"use client";

import * as React from "react";
import Link from "next/link";
import {
  Car,
  CheckCircle2,
  Fuel,
  MapPin,
  Settings2,
  ShieldCheck,
  Snowflake,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { RentalVehicle } from "@/types/rental";
import { resolveRentalMediaUrl } from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";
import {
  FUEL_LABELS,
  RENTAL_CATEGORY_LABELS,
  TRANSMISSION_LABELS,
  formatDriverRateLabel,
} from "./rental-helpers";

interface RentalCarCardProps {
  vehicle: RentalVehicle;
  searchQueryString?: string;
}

export function RentalCarCard({ vehicle, searchQueryString }: RentalCarCardProps) {
  const coverUrl = resolveRentalMediaUrl(vehicle.cover_thumb_url || vehicle.cover_image_url);
  const href = searchQueryString ? `/cars/${vehicle.id}?${searchQueryString}` : `/cars/${vehicle.id}`;
  const dailyRate = vehicle.pricing?.daily_rate_paise ?? 0;
  const securityDeposit = vehicle.pricing?.security_deposit_paise ?? 0;

  return (
    <Link
      href={href}
      className="group flex flex-col overflow-hidden rounded-2xl border border-surface-border bg-surface-primary shadow-card transition-all hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md"
    >
      <div className="relative aspect-[16/10] w-full overflow-hidden bg-surface-secondary">
        {coverUrl ? (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={coverUrl}
            alt={vehicle.title}
            className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-text-muted">
            <Car className="h-10 w-10 opacity-40" />
          </div>
        )}

        <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
          <Badge variant="dark" className="backdrop-blur-sm">
            {RENTAL_CATEGORY_LABELS[vehicle.vehicle_category] || vehicle.vehicle_category}
          </Badge>
          {!vehicle.is_currently_available && (
            <Badge variant="warning">Unavailable for selected dates</Badge>
          )}
        </div>

        {vehicle.provider?.is_verified && (
          <span
            title="Verified Reisen Partner"
            className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 shadow-sm"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Verified Partner
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col justify-between p-4 sm:p-5">
        <div className="space-y-2.5">
          <div>
            <div className="flex items-start justify-between gap-2">
              <h3 className="line-clamp-1 text-base font-bold text-text-primary group-hover:text-brand-600">
                {vehicle.title}
              </h3>
              {vehicle.model_year && (
                <span className="shrink-0 rounded bg-surface-tertiary px-1.5 py-0.5 text-[11px] font-medium text-text-secondary">
                  {vehicle.model_year}
                </span>
              )}
            </div>
            <p className="mt-0.5 flex items-center gap-1 text-xs text-text-secondary">
              <MapPin className="h-3.5 w-3.5 shrink-0 text-brand-500" />
              <span className="truncate">
                {vehicle.city_name ? `${vehicle.city_name} · ` : ""}
                {vehicle.provider?.business_name || "Rental Partner"}
              </span>
            </p>
          </div>

          <div className="grid grid-cols-2 gap-1.5 text-xs text-text-secondary sm:flex sm:flex-wrap sm:gap-2">
            <span className="inline-flex items-center gap-1 rounded-md bg-surface-secondary px-2 py-1">
              <Users className="h-3.5 w-3.5 text-text-muted" />
              {vehicle.seating_capacity} Seats
            </span>
            <span className="inline-flex items-center gap-1 rounded-md bg-surface-secondary px-2 py-1">
              <Settings2 className="h-3.5 w-3.5 text-text-muted" />
              {TRANSMISSION_LABELS[vehicle.transmission] || vehicle.transmission}
            </span>
            <span className="inline-flex items-center gap-1 rounded-md bg-surface-secondary px-2 py-1">
              <Fuel className="h-3.5 w-3.5 text-text-muted" />
              {FUEL_LABELS[vehicle.fuel_type] || vehicle.fuel_type}
            </span>
            {vehicle.has_ac && (
              <span className="inline-flex items-center gap-1 rounded-md bg-surface-secondary px-2 py-1">
                <Snowflake className="h-3.5 w-3.5 text-text-muted" />
                AC
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {vehicle.supports_self_drive && (
              <Badge variant="default" className="text-[11px]">
                Self-Drive
              </Badge>
            )}
            {vehicle.driver_available && vehicle.supports_with_driver && (
              <Badge variant="brand" className="text-[11px]">
                Driver Available +
                {formatDriverRateLabel(vehicle.driver_charge_paise, vehicle.driver_charge_type)}
              </Badge>
            )}
          </div>
        </div>

        <div className="mt-4 flex items-end justify-between border-t border-surface-border pt-3">
          <div>
            <p className="text-lg font-extrabold text-text-primary">
              {formatINR(dailyRate)}
              <span className="text-xs font-normal text-text-secondary"> / day</span>
            </p>
            <p className="flex items-center gap-1 text-[11px] text-text-muted">
              <ShieldCheck className="h-3 w-3 text-emerald-600" />
              {securityDeposit > 0
                ? `${formatINR(securityDeposit)} refundable deposit`
                : "No extra deposit listed"}
            </p>
          </div>
          <span className="rounded-lg bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white transition-colors group-hover:bg-brand-600">
            View & Book
          </span>
        </div>
      </div>
    </Link>
  );
}
