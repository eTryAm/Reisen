"use client";

import dynamic from "next/dynamic";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import type { CaptainNavigationMapProps } from "./CaptainNavigationMapInner";

const CaptainNavigationMapInner = dynamic(
  () => import("./CaptainNavigationMapInner"),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[300px] sm:h-[360px] w-full items-center justify-center rounded-2xl border border-surface-border bg-slate-100">
        <LoadingSpinner label="Loading captain navigation map..." />
      </div>
    ),
  }
);

export type { CaptainNavigationMapProps } from "./CaptainNavigationMapInner";

export function CaptainNavigationMap(props: CaptainNavigationMapProps) {
  return <CaptainNavigationMapInner {...props} />;
}
