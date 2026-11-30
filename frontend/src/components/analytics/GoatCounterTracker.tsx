"use client";

import * as React from "react";
import Script from "next/script";
import { usePathname, useSearchParams } from "next/navigation";
import { useSiteConfig } from "@/hooks/useSiteConfig";

declare global {
  interface Window {
    goatcounter?: {
      count?: (vars?: { path?: string; title?: string; event?: boolean }) => void;
    };
  }
}

function GoatCounterInner() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { data: siteConfig } = useSiteConfig();

  const [scriptLoaded, setScriptLoaded] = React.useState(false);
  const lastTrackedPathRef = React.useRef<string>("");

  const countEndpoint = React.useMemo(() => {
    if (!siteConfig?.analytics_enabled || !siteConfig.goatcounter_url) {
      return null;
    }
    return `${siteConfig.goatcounter_url.replace(/\/$/, "")}/count`;
  }, [siteConfig?.analytics_enabled, siteConfig?.goatcounter_url]);

  React.useEffect(() => {
    lastTrackedPathRef.current = "";
  }, [countEndpoint]);

  React.useEffect(() => {
    if (!countEndpoint || typeof window === "undefined") {
      return;
    }
    if (!scriptLoaded && !window.goatcounter?.count) {
      return;
    }
    const qs = searchParams?.toString() || "";
    const fullPath = `${pathname || "/"}${qs ? `?${qs}` : ""}`;
    if (lastTrackedPathRef.current === fullPath) {
      return;
    }
    if (typeof window.goatcounter?.count === "function") {
      lastTrackedPathRef.current = fullPath;
      window.goatcounter.count({
        path: fullPath,
        title: typeof document !== "undefined" ? document.title : undefined,
      });
    }
  }, [countEndpoint, pathname, searchParams, scriptLoaded]);

  if (!countEndpoint) {
    return null;
  }

  return (
    <Script
      id="reisen-goatcounter-script"
      src="https://gc.zgo.at/count.js"
      data-goatcounter={countEndpoint}
      data-goatcounter-settings='{"no_onload": true}'
      strategy="afterInteractive"
      onLoad={() => setScriptLoaded(true)}
    />
  );
}

export function GoatCounterTracker() {
  return (
    <React.Suspense fallback={null}>
      <GoatCounterInner />
    </React.Suspense>
  );
}
