"use client";

import * as React from "react";
import { Check, Clock, Lock, Users } from "lucide-react";
import { RideCategoryEstimateItem } from "@/types";
import { VehicleIllustration } from "@/components/shared/VehicleIllustration";
import { cn, formatDistance, formatDuration, formatINR } from "@/lib/utils";

interface VehicleSelectorProps {
  categories: RideCategoryEstimateItem[];
  selectedSlug: string;
  onSelect: (item: RideCategoryEstimateItem) => void;
  className?: string;
}

export function VehicleSelector({
  categories,
  selectedSlug,
  onSelect,
  className,
}: VehicleSelectorProps) {
  if (!categories.length) {
    return null;
  }

  return (
    <div
      className={cn("space-y-2.5", className)}
      role="radiogroup"
      aria-label="Choose vehicle category"
    >
      <div className="flex items-center justify-between px-0.5">
        <p className="text-xs font-bold uppercase tracking-wider text-text-secondary">
          Choose Ride Option
        </p>
        <p className="text-[11px] text-text-muted">
          Tap a vehicle to compare fares
        </p>
      </div>

      <div className="space-y-2">
        {categories.map((item) => {
          const isComingSoon = item.is_coming_soon;
          const isBookable = Boolean(item.is_bookable) && !isComingSoon;
          const isSelected = isBookable && item.vehicle_category_slug === selectedSlug;
          const hasPromo = isBookable && item.promo_discount_paise > 0;
          const origFare = item.estimated_fare_paise + item.promo_discount_paise;

          return (
            <button
              key={item.vehicle_category_id || item.vehicle_category_slug}
              type="button"
              role="radio"
              aria-checked={isSelected}
              aria-disabled={!isBookable}
              disabled={!isBookable}
              onClick={() => {
                if (isBookable) onSelect(item);
              }}
              className={cn(
                "group relative flex w-full items-center justify-between gap-3 rounded-xl border p-3 text-left transition-all focus-ring",
                isSelected
                  ? "border-2 border-brand-500 bg-white shadow-md ring-2 ring-brand-500/15"
                  : isBookable
                  ? "border-surface-border bg-white/90 hover:border-brand-300 hover:bg-white hover:shadow-sm"
                  : "cursor-not-allowed border-surface-border/70 bg-slate-50/90 opacity-75"
              )}
            >
              <div className="flex min-w-0 flex-1 items-center gap-3">
                <div
                  className={cn(
                    "relative flex h-12 w-12 shrink-0 items-center justify-center rounded-xl transition-colors",
                    isSelected
                      ? "bg-brand-50"
                      : isComingSoon
                      ? "bg-slate-100 grayscale"
                      : "bg-surface-secondary group-hover:bg-brand-50/60"
                  )}
                >
                  <VehicleIllustration iconKey={item.icon_key} className="h-9 w-11" />
                  {isSelected && (
                    <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-brand-500 text-white shadow">
                      <Check className="h-2.5 w-2.5 stroke-[3]" />
                    </span>
                  )}
                </div>

                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={cn(
                        "text-sm font-bold",
                        isComingSoon ? "text-text-secondary" : "text-text-primary"
                      )}
                    >
                      {item.display_name}
                    </span>
                    <span className="inline-flex items-center gap-0.5 rounded-md bg-surface-tertiary px-1.5 py-0.5 text-[10px] font-semibold text-text-secondary">
                      <Users className="h-2.5 w-2.5" />
                      {item.capacity}
                    </span>
                    {isComingSoon && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                        <Lock className="h-2.5 w-2.5" />
                        Coming Soon
                      </span>
                    )}
                    {!isComingSoon && !item.area_available && (
                      <span className="inline-flex items-center rounded-full bg-slate-200 px-2 py-0.5 text-[10px] font-semibold text-slate-700">
                        Area Paused
                      </span>
                    )}
                  </div>

                  {isBookable ? (
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-text-secondary">
                      {item.estimated_arrival_minutes != null && (
                        <span className="inline-flex items-center gap-1 font-semibold text-status-success">
                          <Clock className="h-3 w-3" />
                          {item.estimated_arrival_minutes} min away
                        </span>
                      )}
                      <span>
                        {formatDistance(item.estimated_distance_km)} •{" "}
                        {formatDuration(item.estimated_duration_minutes)}
                      </span>
                      {item.available_captains_count > 0 && (
                        <span className="text-[10px] text-text-muted">
                          • {item.available_captains_count} nearby
                        </span>
                      )}
                    </div>
                  ) : (
                    <p className="truncate text-[11px] text-text-muted">
                      {item.tagline || item.availability_message}
                    </p>
                  )}
                </div>
              </div>

              <div className="shrink-0 text-right">
                {isComingSoon ? (
                  <span className="text-xs font-semibold text-text-muted">
                    Launching Soon
                  </span>
                ) : !isBookable ? (
                  <span className="text-xs font-semibold text-text-muted">
                    Unavailable
                  </span>
                ) : (
                  <>
                    <p
                      className={cn(
                        "text-base font-extrabold sm:text-lg",
                        isSelected ? "text-brand-600" : "text-text-primary"
                      )}
                    >
                      {formatINR(item.estimated_fare_paise)}
                    </p>
                    {hasPromo ? (
                      <p className="text-[10px] text-text-muted line-through">
                        {formatINR(origFare)}
                      </p>
                    ) : (
                      <p className="text-[10px] text-text-muted">Cash</p>
                    )}
                  </>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
