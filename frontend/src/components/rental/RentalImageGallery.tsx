"use client";

import * as React from "react";
import { Car, ChevronLeft, ChevronRight, Expand, X } from "lucide-react";
import { RentalVehicleImage } from "@/types/rental";
import { resolveRentalMediaUrl } from "@/hooks/useRentals";
import { cn } from "@/lib/utils";

interface RentalImageGalleryProps {
  images: RentalVehicleImage[];
  title: string;
}

export function RentalImageGallery({ images, title }: RentalImageGalleryProps) {
  const visibleImages = React.useMemo(
    () =>
      [...images]
        .filter((img) => !img.is_hidden_by_admin)
        .sort((a, b) => Number(b.is_cover) - Number(a.is_cover) || a.sort_order - b.sort_order),
    [images]
  );

  const [activeIndex, setActiveIndex] = React.useState(0);
  const [lightboxOpen, setLightboxOpen] = React.useState(false);

  React.useEffect(() => {
    if (activeIndex >= visibleImages.length) {
      setActiveIndex(0);
    }
  }, [activeIndex, visibleImages.length]);

  const current = visibleImages[activeIndex];
  const displayUrl = current ? resolveRentalMediaUrl(current.url) : null;

  const goPrev = () => {
    setActiveIndex((prev) => (prev - 1 + visibleImages.length) % visibleImages.length);
  };
  const goNext = () => {
    setActiveIndex((prev) => (prev + 1) % visibleImages.length);
  };

  if (visibleImages.length === 0 || !displayUrl) {
    return (
      <div className="flex aspect-[16/10] w-full flex-col items-center justify-center rounded-2xl border border-dashed border-surface-border bg-surface-secondary text-text-muted">
        <Car className="mb-2 h-12 w-12 opacity-40" />
        <p className="text-sm font-medium">No photos uploaded for this car yet</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="group relative aspect-[16/10] w-full overflow-hidden rounded-2xl border border-surface-border bg-slate-900">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={displayUrl}
          alt={`${title} - ${current.image_category.replace(/_/g, " ")}`}
          className="h-full w-full object-cover transition-transform duration-300"
        />

        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/60 to-transparent" />

        <div className="absolute bottom-3 left-3 flex items-center gap-2">
          <span className="rounded-full bg-black/70 px-2.5 py-1 text-xs font-medium capitalize text-white backdrop-blur-sm">
            {current.image_category.replace(/_/g, " ")}
          </span>
          <span className="rounded-full bg-black/60 px-2.5 py-1 text-xs text-white/90">
            {activeIndex + 1} / {visibleImages.length}
          </span>
        </div>

        <button
          type="button"
          onClick={() => setLightboxOpen(true)}
          aria-label="Open enlarged photo viewer"
          className="absolute bottom-3 right-3 inline-flex items-center gap-1.5 rounded-lg bg-black/70 px-3 py-1.5 text-xs font-medium text-white backdrop-blur-sm transition-colors hover:bg-black"
        >
          <Expand className="h-3.5 w-3.5" />
          Zoom
        </button>

        {visibleImages.length > 1 && (
          <>
            <button
              type="button"
              onClick={goPrev}
              aria-label="Previous photo"
              className="absolute left-3 top-1/2 -translate-y-1/2 rounded-full bg-black/60 p-2 text-white backdrop-blur-sm transition hover:bg-black"
            >
              <ChevronLeft className="h-5 w-5" />
            </button>
            <button
              type="button"
              onClick={goNext}
              aria-label="Next photo"
              className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full bg-black/60 p-2 text-white backdrop-blur-sm transition hover:bg-black"
            >
              <ChevronRight className="h-5 w-5" />
            </button>
          </>
        )}
      </div>

      {visibleImages.length > 1 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {visibleImages.map((img, idx) => {
            const thumb = resolveRentalMediaUrl(img.thumb_url || img.url);
            return (
              <button
                key={img.id}
                type="button"
                onClick={() => setActiveIndex(idx)}
                className={cn(
                  "relative h-16 w-24 shrink-0 overflow-hidden rounded-lg border-2 transition-all",
                  idx === activeIndex
                    ? "border-brand-500 ring-2 ring-brand-500/30"
                    : "border-transparent opacity-75 hover:opacity-100"
                )}
              >
                {thumb && (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    src={thumb}
                    alt={`${title} thumbnail ${idx + 1}`}
                    className="h-full w-full object-cover"
                  />
                )}
              </button>
            );
          })}
        </div>
      )}

      {lightboxOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4"
          role="dialog"
          aria-modal="true"
          aria-label={`${title} photo gallery`}
        >
          <button
            type="button"
            onClick={() => setLightboxOpen(false)}
            aria-label="Close photo viewer"
            className="absolute right-4 top-4 rounded-full bg-white/15 p-2.5 text-white hover:bg-white/25"
          >
            <X className="h-5 w-5" />
          </button>

          {visibleImages.length > 1 && (
            <>
              <button
                type="button"
                onClick={goPrev}
                aria-label="Previous photo"
                className="absolute left-4 top-1/2 -translate-y-1/2 rounded-full bg-white/15 p-3 text-white hover:bg-white/25"
              >
                <ChevronLeft className="h-6 w-6" />
              </button>
              <button
                type="button"
                onClick={goNext}
                aria-label="Next photo"
                className="absolute right-4 top-1/2 -translate-y-1/2 rounded-full bg-white/15 p-3 text-white hover:bg-white/25"
              >
                <ChevronRight className="h-6 w-6" />
              </button>
            </>
          )}

          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={displayUrl}
            alt={title}
            className="max-h-[85vh] max-w-[92vw] rounded-xl object-contain"
          />
        </div>
      )}
    </div>
  );
}
