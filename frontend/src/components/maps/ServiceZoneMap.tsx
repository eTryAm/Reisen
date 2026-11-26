"use client";

import dynamic from "next/dynamic";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import type { ServiceZoneMapProps } from "./ServiceZoneMapInner";

const ServiceZoneMapInner = dynamic(() => import("./ServiceZoneMapInner"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[460px] w-full items-center justify-center rounded-2xl border border-surface-border bg-slate-100">
      <LoadingSpinner label="Loading interactive map..." />
    </div>
  ),
});

export type { ServiceZoneMapProps, MapPinPoint } from "./ServiceZoneMapInner";

export function ServiceZoneMap(props: ServiceZoneMapProps) {
  return <ServiceZoneMapInner {...props} />;
}
