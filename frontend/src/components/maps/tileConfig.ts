"use client";

import L from "leaflet";
import type { MapsClientConfig } from "@/types";

const DEV_OSM_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const DEFAULT_ATTRIBUTION = "&copy; OpenStreetMap contributors";

function isPlaceholderValue(val?: string | null): boolean {
  const low = (val || "").trim().toLowerCase();
  return (
    !low ||
    low.includes("your-") ||
    low.includes("placeholder") ||
    low.includes("replace_with") ||
    low.includes("changeme")
  );
}

export interface ResolvedTileConfig {
  url: string | null;
  attribution: string;
  warning: string | null;
}

export function resolveMapTileConfig(
  runtimeConfig?: MapsClientConfig | null
): ResolvedTileConfig {
  const envUrl = (process.env.NEXT_PUBLIC_MAP_TILE_URL || "").trim();
  const envAttr = (process.env.NEXT_PUBLIC_MAP_TILE_ATTRIBUTION || "").trim();

  const candidateUrl = !isPlaceholderValue(envUrl)
    ? envUrl
    : runtimeConfig?.tile_url && !isPlaceholderValue(runtimeConfig.tile_url)
    ? runtimeConfig.tile_url.trim()
    : "";

  const attribution =
    envAttr || runtimeConfig?.tile_attribution || DEFAULT_ATTRIBUTION;

  const isProd = process.env.NODE_ENV === "production";

  if (candidateUrl) {
    if (isProd && candidateUrl.toLowerCase().includes("tile.openstreetmap.org")) {
      return {
        url: null,
        attribution,
        warning:
          "Configure a commercial tile provider (NEXT_PUBLIC_MAP_TILE_URL / MAP_TILE_URL) for production traffic.",
      };
    }
    return { url: candidateUrl, attribution, warning: null };
  }

  if (!isProd) {
    return { url: DEV_OSM_TILE_URL, attribution, warning: null };
  }

  return {
    url: null,
    attribution,
    warning:
      "Map tile URL is not configured for production (set MAP_TILE_URL / NEXT_PUBLIC_MAP_TILE_URL).",
  };
}

export function createMapPinIcon(
  color: string,
  label: string,
  draggableHint = false
) {
  return L.divIcon({
    className: "reisen-map-pin",
    html: `<div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);cursor:${
      draggableHint ? "grab" : "pointer"
    };">
      <div style="background:${color};color:#fff;font-size:11px;font-weight:700;padding:3px 8px;border-radius:9999px;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,0.28);border:2px solid #fff;">${label}</div>
      <div style="width:12px;height:12px;background:${color};border:2.5px solid #fff;border-radius:9999px;margin-top:2px;box-shadow:0 1px 4px rgba(0,0,0,0.35);"></div>
    </div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}
