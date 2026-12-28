"use client";

import * as React from "react";
import {
  Clock,
  Crosshair,
  Home,
  Loader2,
  MapPin,
  Navigation,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { Input } from "@/components/ui/Input";
import { AutocompletePrediction } from "@/types";
import {
  formatShortDistance,
  haversineKm,
} from "@/lib/geolocation";
import { LatLngPoint } from "@/components/maps/PassengerRideMap";
import { cn } from "@/lib/utils";

interface LocationSearchInputProps {
  mode: "pickup" | "dropoff";
  label: string;
  placeholder: string;
  value: string;
  onChangeValue: (val: string) => void;
  suggestions: AutocompletePrediction[];
  isFetching?: boolean;
  focused: boolean;
  onFocusChange: (focused: boolean) => void;
  selectModeActive: boolean;
  onToggleSelectMode: () => void;
  onSelectPrediction: (pred: AutocompletePrediction) => void;
  onClear: () => void;
  onResolveTyped: () => void;
  onUseGps?: () => void;
  detectingGps?: boolean;
  gpsAccuracyLabel?: string | null;
  biasOrigin?: { lat: number; lng: number } | null;
  selectedAreaName?: string | null;
  pinButtonLabel?: string;
  className?: string;
}

function HighlightMatch({ text, query }: { text: string; query: string }) {
  const cleanQ = query.trim();
  if (cleanQ.length < 2) {
    return <>{text}</>;
  }
  const idx = text.toLowerCase().indexOf(cleanQ.toLowerCase());
  if (idx < 0) {
    return <>{text}</>;
  }
  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + cleanQ.length);
  const after = text.slice(idx + cleanQ.length);
  return (
    <>
      {before}
      <mark className="rounded bg-brand-100 px-0.5 font-semibold text-brand-900">
        {match}
      </mark>
      {after}
    </>
  );
}

export function LocationSearchInput({
  mode,
  label,
  placeholder,
  value,
  onChangeValue,
  suggestions,
  isFetching = false,
  focused,
  onFocusChange,
  selectModeActive,
  onToggleSelectMode,
  onSelectPrediction,
  onClear,
  onResolveTyped,
  onUseGps,
  detectingGps = false,
  gpsAccuracyLabel,
  biasOrigin,
  selectedAreaName,
  pinButtonLabel = "Pick on Map",
  className,
}: LocationSearchInputProps) {
  const [highlightedIndex, setHighlightedIndex] = React.useState(-1);

  React.useEffect(() => {
    setHighlightedIndex(-1);
  }, [value, focused]);

  const trimmed = value.trim();
  const isPickup = mode === "pickup";

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      onFocusChange(false);
      return;
    }
    if (e.key === "ArrowDown") {
      if (suggestions.length > 0) {
        e.preventDefault();
        setHighlightedIndex((prev) =>
          prev < suggestions.length - 1 ? prev + 1 : 0
        );
      }
      return;
    }
    if (e.key === "ArrowUp") {
      if (suggestions.length > 0) {
        e.preventDefault();
        setHighlightedIndex((prev) =>
          prev > 0 ? prev - 1 : suggestions.length - 1
        );
      }
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      if (highlightedIndex >= 0 && suggestions[highlightedIndex]) {
        onSelectPrediction(suggestions[highlightedIndex]);
        onFocusChange(false);
      } else {
        onFocusChange(false);
        onResolveTyped();
      }
    }
  };

  return (
    <div className="relative min-w-0 space-y-1">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <label
            className={cn(
              "inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider",
              isPickup ? "text-status-success" : "text-brand-600"
            )}
          >
            <span
              className={cn(
                "h-2 w-2",
                isPickup ? "rounded-full bg-status-success" : "rounded-sm bg-brand-500"
              )}
            />
            {label}
          </label>
          {isPickup && gpsAccuracyLabel && (
            <span className="hidden sm:inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
              {gpsAccuracyLabel}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {isPickup && onUseGps && (
            <button
              type="button"
              onClick={onUseGps}
              disabled={detectingGps}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand-600 hover:underline disabled:opacity-50"
            >
              {detectingGps ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Crosshair className="h-3 w-3" />
              )}
              {detectingGps ? "Locking GPS..." : "Use GPS"}
            </button>
          )}
          <button
            type="button"
            onClick={onToggleSelectMode}
            className={cn(
              "rounded px-1.5 py-0.5 text-[11px] font-semibold",
              selectModeActive
                ? "bg-brand-500 text-white"
                : "bg-white text-text-secondary hover:text-text-primary"
            )}
          >
            {selectModeActive ? "Tap Map..." : pinButtonLabel}
          </button>
        </div>
      </div>

      <Input
        placeholder={placeholder}
        value={value}
        onFocus={() => onFocusChange(true)}
        onBlur={() => setTimeout(() => onFocusChange(false), 180)}
        onChange={(e) => {
          onChangeValue(e.target.value);
          if (!focused) onFocusChange(true);
        }}
        onKeyDown={handleKeyDown}
        leftIcon={
          isPickup ? (
            <Navigation className="h-4 w-4 text-status-success" />
          ) : (
            <Search className="h-4 w-4 text-brand-500" />
          )
        }
        rightIcon={
          isFetching ? (
            <Loader2 className="h-4 w-4 animate-spin text-text-muted" />
          ) : value ? (
            <button
              type="button"
              aria-label={`Clear ${label.toLowerCase()}`}
              onClick={onClear}
              className="rounded p-0.5 text-text-muted hover:text-text-primary"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          ) : undefined
        }
        className={className}
      />

      {focused && (
        <div className="absolute left-0 right-0 top-full z-30 mt-1 max-h-72 overflow-x-hidden overflow-y-auto rounded-xl border border-surface-border bg-white shadow-hover">
          {isPickup && onUseGps && trimmed.length < 2 && (
            <button
              type="button"
              onMouseDown={(e) => {
                e.preventDefault();
                onFocusChange(false);
                onUseGps();
              }}
              className="flex w-full items-center justify-between gap-2 border-b border-surface-border/70 bg-brand-50/40 px-3.5 py-2.5 text-left text-xs font-semibold text-brand-700 hover:bg-brand-50"
            >
              <span className="flex items-center gap-2">
                <Crosshair className="h-4 w-4 shrink-0" />
                Use Exact Current GPS Location
              </span>
              {gpsAccuracyLabel && (
                <span className="text-[10px] font-medium text-brand-600">
                  {gpsAccuracyLabel}
                </span>
              )}
            </button>
          )}

          {selectedAreaName && (
            <div className="flex items-center gap-1.5 border-b border-surface-border/60 bg-slate-50 px-3.5 py-1.5 text-[11px] font-medium text-text-secondary">
              <Sparkles className="h-3 w-3 shrink-0 text-brand-500" />
              <span>
                Showing nearby places around{" "}
                <strong className="text-text-primary">{selectedAreaName}</strong>
              </span>
            </div>
          )}

          {isFetching && trimmed.length >= 2 && (
            <div className="flex items-center gap-2 border-b border-surface-border/60 bg-surface-secondary/50 px-3.5 py-2 text-xs text-text-muted">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />
              Searching nearby streets, landmarks &amp; stations...
            </div>
          )}

          {suggestions.length > 0 ? (
            suggestions.map((pred, idx) => {
              const computedKm =
                pred.distance_km != null
                  ? pred.distance_km
                  : biasOrigin &&
                      pred.latitude != null &&
                      pred.longitude != null
                    ? haversineKm(
                        biasOrigin.lat,
                        biasOrigin.lng,
                        pred.latitude,
                        pred.longitude
                      )
                    : null;
              const distLabel = formatShortDistance(computedKm);
              const isHighlighted = idx === highlightedIndex;

              return (
                <button
                  key={pred.place_id}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onSelectPrediction(pred);
                  }}
                  onMouseEnter={() => setHighlightedIndex(idx)}
                  className={cn(
                    "flex w-full items-start justify-between gap-2.5 border-b border-surface-border/60 px-3.5 py-2.5 text-left last:border-0 transition-colors",
                    isHighlighted ? "bg-brand-50/70" : "hover:bg-surface-secondary"
                  )}
                >
                  <div className="flex min-w-0 flex-1 items-start gap-2.5">
                    {pred.result_type === "recent" ? (
                      <Clock className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
                    ) : pred.result_type === "saved" ? (
                      <Home className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                    ) : (
                      <MapPin
                        className={cn(
                          "mt-0.5 h-4 w-4 shrink-0",
                          isPickup ? "text-status-success" : "text-brand-500"
                        )}
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-text-primary">
                        <HighlightMatch
                          text={pred.main_text || pred.description}
                          query={value}
                        />
                      </p>
                      {pred.secondary_text && (
                        <p className="truncate text-xs text-text-muted">
                          {pred.secondary_text}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-col items-end gap-0.5">
                    {distLabel && (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                        {distLabel}
                      </span>
                    )}
                    {pred.result_type === "service_zone" && (
                      <span
                        className={cn(
                          "rounded px-1.5 py-0.5 text-[10px] font-semibold",
                          isPickup
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-brand-50 text-brand-700"
                        )}
                      >
                        Area
                      </span>
                    )}
                  </div>
                </button>
              );
            })
          ) : !isFetching ? (
            <p className="px-3.5 py-3 text-xs text-text-muted">
              {trimmed.length >= 2
                ? "No nearby match found in this area. Try another street/landmark or use Pick on Map."
                : "Type 2+ letters of any colony, chowk, metro, station, or mall."}
            </p>
          ) : null}

          <div className="flex items-center justify-between gap-2 border-t border-surface-border bg-surface-secondary/60 px-3.5 py-2">
            {trimmed.length >= 2 ? (
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  onFocusChange(false);
                  onResolveTyped();
                }}
                className="truncate text-xs font-semibold text-brand-600 hover:underline"
              >
                Search &ldquo;{trimmed}&rdquo;
              </button>
            ) : (
              <span className="text-[11px] text-text-muted">
                Or adjust pin directly on map
              </span>
            )}
            <button
              type="button"
              onMouseDown={(e) => {
                e.preventDefault();
                onFocusChange(false);
                onToggleSelectMode();
              }}
              className="shrink-0 text-xs font-semibold text-text-primary hover:text-brand-600"
            >
              Pin on Map
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function sortAndFilterNearbyPredictions(
  predictions: AutocompletePrediction[],
  query: string,
  origin?: LatLngPoint | { lat: number; lng: number } | null,
  maxRadiusKm = 80
): AutocompletePrediction[] {
  const q = query.trim().toLowerCase();
  const tokens = q ? q.split(/\s+/).filter(Boolean) : [];

  const withDistances = predictions.map((item) => {
    const distance_km =
      item.distance_km != null
        ? item.distance_km
        : origin && item.latitude != null && item.longitude != null
          ? Number(haversineKm(origin.lat, origin.lng, item.latitude, item.longitude).toFixed(2))
          : null;
    return { ...item, distance_km };
  });

  const hasLocal =
    origin != null &&
    withDistances.some(
      (p) => p.distance_km != null && p.distance_km <= maxRadiusKm
    );

  const filtered = hasLocal
    ? withDistances.filter(
        (p) =>
          p.result_type === "saved" ||
          p.distance_km == null ||
          p.distance_km <= maxRadiusKm
      )
    : withDistances;

  return filtered.sort((a, b) => {
    // Keep saved places easily accessible at top when query is short or matches
    const typeScore = (item: AutocompletePrediction) => {
      if (item.result_type === "saved") return 0;
      if (item.result_type === "recent" && tokens.length < 2) return 1;
      return 2;
    };
    const ta = typeScore(a);
    const tb = typeScore(b);
    if (ta !== tb) return ta - tb;

    const textScore = (item: AutocompletePrediction) => {
      if (!q) return 0;
      const main = (item.main_text || item.description).trim().toLowerCase();
      if (main.startsWith(q)) return 0;
      const words = main.replace(/[,.-]/g, " ").split(/\s+/);
      if (words.some((w) => w.startsWith(q))) return 1;
      if (tokens.length > 0 && tokens.every((t) => (item.description || main).toLowerCase().includes(t))) {
        return 2;
      }
      return 3;
    };

    const ma = textScore(a);
    const mb = textScore(b);
    if (ma !== mb) return ma - mb;

    const da = a.distance_km ?? 9999;
    const db = b.distance_km ?? 9999;
    return da - db;
  });
}
