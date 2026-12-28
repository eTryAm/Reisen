"use client";

import dynamic from "next/dynamic";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import type { PassengerRideMapProps } from "./PassengerRideMapInner";

const PassengerRideMapInner = dynamic(() => import("./PassengerRideMapInner"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[260px] w-full items-center justify-center rounded-2xl border border-surface-border bg-slate-100 sm:h-[380px] lg:h-[620px]">
      <LoadingSpinner label="Loading interactive ride map..." />
    </div>
  ),
});

export type { PassengerRideMapProps, LatLngPoint } from "./PassengerRideMapInner";

export function PassengerRideMap(props: PassengerRideMapProps) {
  return <PassengerRideMapInner {...props} />;
}
