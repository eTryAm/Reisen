"use client";

import * as React from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  AlertTriangle,
  Bike,
  Crosshair,
  Layers,
  Loader2,
  LocateFixed,
  MapPin,
} from "lucide-react";
import { NearbyCaptain, ServiceZone } from "@/types";
import { extractZoneRing, getCityCenter } from "./CityCenterHelper";
import { createMapPinIcon, resolveMapTileConfig } from "./tileConfig";
import { getAccurateCurrentPosition } from "@/lib/geolocation";
import { useMapsClientConfig } from "@/hooks/usePassenger";
import { cn } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

export interface LatLngPoint {
  lat: number;
  lng: number;
  label?: string;
  updatedAt?: string | null;
  isStale?: boolean;
}

export interface PassengerRideMapProps {
  cityNameOrSlug?: string | null;
  zones?: ServiceZone[];
  pickup?: LatLngPoint | null;
  destination?: LatLngPoint | null;
  userLocation?: { lat: number; lng: number; accuracy?: number } | null;
  nearbyCaptains?: NearbyCaptain[];
  captainLocation?: LatLngPoint | null;
  routeCoordinates?: number[][] | null; // [[lat, lng], ...]
  routeLoading?: boolean;
  routeError?: string | null;
  selectMode?: "pickup" | "dropoff" | null;
  onMapSelect?: (lat: number, lng: number) => void;
  onPickupDragEnd?: (lat: number, lng: number) => void;
  onDestDragEnd?: (lat: number, lng: number) => void;
  onLocateMe?: (lat: number, lng: number, accuracy?: number) => void;
  heightClassName?: string;
  className?: string;
}

function createCurrentUserIcon() {
  return L.divIcon({
    className: "reisen-user-dot",
    html: `<div style="position:relative;width:18px;height:18px;transform:translate(-50%,-50%);">
      <div style="position:absolute;inset:-4px;border-radius:9999px;background:rgba(37,99,235,0.22);"></div>
      <div style="width:18px;height:18px;border-radius:9999px;background:#2563eb;border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);"></div>
    </div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

function createNearbyBikeIcon(categorySlug?: string | null) {
  const norm = (categorySlug || "bike").toLowerCase();
  const isErick = norm === "e_rickshaw";
  const isAuto = norm === "auto";
  const emoji = isErick || isAuto ? "🛺" : "🛵";
  const bg = isErick ? "#065f46" : isAuto ? "#92400e" : "#0f172a";
  const color = isErick ? "#6ee7b7" : isAuto ? "#fde68a" : "#fb923c";
  return L.divIcon({
    className: "reisen-nearby-bike",
    html: `<div style="transform:translate(-50%,-50%);width:28px;height:28px;border-radius:9999px;background:${bg};color:${color};border:2px solid #fff;display:flex;align-items:center;justify-content:center;font-size:14px;box-shadow:0 2px 6px rgba(0,0,0,0.3);">${emoji}</div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

function createCaptainMarkerIcon(label: string, isStale: boolean) {
  const bg = isStale ? "#64748b" : "#2563eb";
  const badgeText = isStale ? `${label} (Stale)` : label;
  return L.divIcon({
    className: "reisen-captain-live-pin",
    html: `<div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);">
      <div style="background:${bg};color:#fff;font-size:11px;font-weight:700;padding:3px 8px;border-radius:9999px;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,0.3);border:2px solid #fff;">🛵 ${badgeText}</div>
      <div style="width:12px;height:12px;background:${bg};border:2.5px solid #fff;border-radius:9999px;margin-top:2px;box-shadow:0 1px 4px rgba(0,0,0,0.35);"></div>
    </div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

export default function PassengerRideMapInner({
  cityNameOrSlug,
  zones = [],
  pickup,
  destination,
  userLocation,
  nearbyCaptains = [],
  captainLocation,
  routeCoordinates,
  routeLoading = false,
  routeError = null,
  selectMode = null,
  onMapSelect,
  onPickupDragEnd,
  onDestDragEnd,
  onLocateMe,
  heightClassName = "h-[260px] sm:h-[380px] lg:h-[620px]",
  className,
}: PassengerRideMapProps) {
  const mapContainerRef = React.useRef<HTMLDivElement | null>(null);
  const leafletMapRef = React.useRef<L.Map | null>(null);
  const tileLayerRef = React.useRef<L.TileLayer | null>(null);
  const zonesLayerRef = React.useRef<L.LayerGroup | null>(null);
  const routeLayerRef = React.useRef<L.LayerGroup | null>(null);
  const nearbyLayerRef = React.useRef<L.LayerGroup | null>(null);
  const userLayerRef = React.useRef<L.LayerGroup | null>(null);

  const pickupMarkerRef = React.useRef<L.Marker | null>(null);
  const destMarkerRef = React.useRef<L.Marker | null>(null);
  const captainMarkerRef = React.useRef<L.Marker | null>(null);
  const lastFitSignatureRef = React.useRef<string>("");

  const mapsConfigQuery = useMapsClientConfig();
  const tileConfig = React.useMemo(
    () => resolveMapTileConfig(mapsConfigQuery.data),
    [mapsConfigQuery.data]
  );
  const staleThresholdSec =
    mapsConfigQuery.data?.captain_stale_seconds ?? 45;

  const [locating, setLocating] = React.useState(false);
  const [nowMs, setNowMs] = React.useState(() => Date.now());

  React.useEffect(() => {
    if (!captainLocation) return;
    const t = setInterval(() => setNowMs(Date.now()), 5000);
    return () => clearInterval(t);
  }, [captainLocation]);

  const isCaptainStale = React.useMemo(() => {
    if (!captainLocation) return false;
    if (captainLocation.isStale) return true;
    if (!captainLocation.updatedAt) return false;
    const updatedMs = Date.parse(captainLocation.updatedAt);
    if (Number.isNaN(updatedMs)) return false;
    return nowMs - updatedMs > staleThresholdSec * 1000;
  }, [captainLocation, nowMs, staleThresholdSec]);

  const selectModeRef = React.useRef(selectMode);
  const onMapSelectRef = React.useRef(onMapSelect);
  const onPickupDragEndRef = React.useRef(onPickupDragEnd);
  const onDestDragEndRef = React.useRef(onDestDragEnd);
  const initialCityRef = React.useRef(cityNameOrSlug);

  selectModeRef.current = selectMode;
  onMapSelectRef.current = onMapSelect;
  onPickupDragEndRef.current = onPickupDragEnd;
  onDestDragEndRef.current = onDestDragEnd;

  // Initialize Leaflet map once
  React.useEffect(() => {
    if (!mapContainerRef.current || leafletMapRef.current) return;

    const center = getCityCenter(initialCityRef.current);
    const map = L.map(mapContainerRef.current, {
      center: [center.lat, center.lng],
      zoom: center.zoom,
      zoomControl: true,
    });

    const zonesLayer = L.layerGroup().addTo(map);
    const routeLayer = L.layerGroup().addTo(map);
    const nearbyLayer = L.layerGroup().addTo(map);
    const userLayer = L.layerGroup().addTo(map);

    map.on("click", (e: L.LeafletMouseEvent) => {
      if (!onMapSelectRef.current) return;
      const lat = Number(e.latlng.lat.toFixed(6));
      const lng = Number(e.latlng.lng.toFixed(6));
      onMapSelectRef.current(lat, lng);
    });

    leafletMapRef.current = map;
    zonesLayerRef.current = zonesLayer;
    routeLayerRef.current = routeLayer;
    nearbyLayerRef.current = nearbyLayer;
    userLayerRef.current = userLayer;

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined" && mapContainerRef.current) {
      resizeObserver = new ResizeObserver(() => {
        map.invalidateSize({ animate: false });
      });
      resizeObserver.observe(mapContainerRef.current);
    }

    return () => {
      resizeObserver?.disconnect();
      map.remove();
      leafletMapRef.current = null;
      tileLayerRef.current = null;
      zonesLayerRef.current = null;
      routeLayerRef.current = null;
      nearbyLayerRef.current = null;
      userLayerRef.current = null;
      pickupMarkerRef.current = null;
      destMarkerRef.current = null;
      captainMarkerRef.current = null;
    };
  }, []);

  // Attach/update configured OSM tile layer
  React.useEffect(() => {
    const map = leafletMapRef.current;
    if (!map) return;

    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
      tileLayerRef.current = null;
    }
    if (tileConfig.url) {
      tileLayerRef.current = L.tileLayer(tileConfig.url, {
        attribution: tileConfig.attribution,
        maxZoom: 19,
      }).addTo(map);
    }
  }, [tileConfig.url, tileConfig.attribution]);

  // Center when active city changes and no route pins are set
  React.useEffect(() => {
    const map = leafletMapRef.current;
    if (!map || pickup || destination) return;
    const center = getCityCenter(cityNameOrSlug);
    map.setView([center.lat, center.lng], center.zoom, { animate: true });
  }, [cityNameOrSlug, pickup, destination]);

  // Render active service zones
  React.useEffect(() => {
    const zonesLayer = zonesLayerRef.current;
    if (!zonesLayer) return;
    zonesLayer.clearLayers();

    zones.forEach((zone) => {
      if (!zone.is_active) return;
      const ring = extractZoneRing(zone.coordinates, zone.geojson);
      if (ring.length < 3) return;

      const latLngs: L.LatLngExpression[] = ring.map(([lng, lat]) => [lat, lng]);
      const borderColor =
        zone.zone_type === "restricted" ? "#dc2626" : "#16a34a";

      const poly = L.polygon(latLngs, {
        color: borderColor,
        weight: 1.5,
        dashArray: "5, 5",
        fillColor: zone.zone_type === "restricted" ? "#dc2626" : "#f97316",
        fillOpacity: 0.08,
      });
      poly.bindTooltip(`${zone.name} (${zone.zone_type})`, { sticky: true });
      poly.addTo(zonesLayer);
    });
  }, [zones]);

  // Render User's current GPS dot & accuracy circle
  React.useEffect(() => {
    const userLayer = userLayerRef.current;
    if (!userLayer) return;
    userLayer.clearLayers();
    if (!userLocation) return;

    if (userLocation.accuracy && userLocation.accuracy > 5) {
      L.circle([userLocation.lat, userLocation.lng], {
        radius: Math.min(userLocation.accuracy, 500),
        color: "#2563eb",
        weight: 1,
        fillColor: "#3b82f6",
        fillOpacity: 0.12,
      }).addTo(userLayer);
    }

    L.marker([userLocation.lat, userLocation.lng], {
      icon: createCurrentUserIcon(),
      interactive: false,
    }).addTo(userLayer);
  }, [userLocation]);

  // Render nearby available bikes before booking
  React.useEffect(() => {
    const nearbyLayer = nearbyLayerRef.current;
    if (!nearbyLayer) return;
    nearbyLayer.clearLayers();

    if (captainLocation) return; // Focus on assigned captain during active ride

    nearbyCaptains.forEach((cap) => {
      const m = L.marker([cap.latitude, cap.longitude], {
        icon: createNearbyBikeIcon(cap.vehicle_category_slug),
      });
      m.bindTooltip(
        `Available ${cap.vehicle_category_name || "Bike"} Captain (${cap.distance_km.toFixed(1)} km away)`
      );
      m.addTo(nearbyLayer);
    });
  }, [nearbyCaptains, captainLocation]);

  // Render Pickup, Destination, and Route (fitBounds only when pickup/dest/route changes)
  React.useEffect(() => {
    const map = leafletMapRef.current;
    const routeLayer = routeLayerRef.current;
    if (!map || !routeLayer) return;

    routeLayer.clearLayers();
    const fitPoints: L.LatLngExpression[] = [];

    if (routeCoordinates && routeCoordinates.length >= 2) {
      const lineCoords: L.LatLngExpression[] = routeCoordinates.map(
        ([lat, lng]) => [lat, lng]
      );
      L.polyline(lineCoords, {
        color: "#f97316",
        weight: 4.5,
        opacity: 0.92,
      }).addTo(routeLayer);
      lineCoords.forEach((pt) => fitPoints.push(pt));
    }

    if (pickup) {
      fitPoints.push([pickup.lat, pickup.lng]);
      if (pickupMarkerRef.current) {
        pickupMarkerRef.current.setLatLng([pickup.lat, pickup.lng]);
      } else {
        const marker = L.marker([pickup.lat, pickup.lng], {
          icon: createMapPinIcon("#16a34a", "Pickup (drag)", true),
          draggable: true,
        });
        marker.on("dragend", () => {
          const pos = marker.getLatLng();
          onPickupDragEndRef.current?.(
            Number(pos.lat.toFixed(6)),
            Number(pos.lng.toFixed(6))
          );
        });
        marker.addTo(map);
        pickupMarkerRef.current = marker;
      }
    } else if (pickupMarkerRef.current) {
      map.removeLayer(pickupMarkerRef.current);
      pickupMarkerRef.current = null;
    }

    if (destination) {
      fitPoints.push([destination.lat, destination.lng]);
      if (destMarkerRef.current) {
        destMarkerRef.current.setLatLng([destination.lat, destination.lng]);
      } else {
        const marker = L.marker([destination.lat, destination.lng], {
          icon: createMapPinIcon("#f97316", "Drop-off (drag)"),
          draggable: true,
        });
        marker.on("dragend", () => {
          const pos = marker.getLatLng();
          onDestDragEndRef.current?.(
            Number(pos.lat.toFixed(6)),
            Number(pos.lng.toFixed(6))
          );
        });
        marker.addTo(map);
        destMarkerRef.current = marker;
      }
    } else if (destMarkerRef.current) {
      map.removeLayer(destMarkerRef.current);
      destMarkerRef.current = null;
    }

    const fitSig = `${pickup?.lat ?? ""},${pickup?.lng ?? ""}|${
      destination?.lat ?? ""
    },${destination?.lng ?? ""}|${routeCoordinates?.length ?? 0}`;

    if (fitSig !== lastFitSignatureRef.current) {
      lastFitSignatureRef.current = fitSig;
      if (fitPoints.length >= 2) {
        map.fitBounds(L.latLngBounds(fitPoints), {
          padding: [48, 48],
          maxZoom: 15,
        });
      } else if (fitPoints.length === 1) {
        map.setView(fitPoints[0], 14, { animate: true });
      }
    }
  }, [pickup, destination, routeCoordinates]);

  // Smoothly update live Captain marker WITHOUT reloading map or stealing camera bounds
  React.useEffect(() => {
    const map = leafletMapRef.current;
    if (!map) return;

    if (!captainLocation) {
      if (captainMarkerRef.current) {
        map.removeLayer(captainMarkerRef.current);
        captainMarkerRef.current = null;
      }
      return;
    }

    const icon = createCaptainMarkerIcon(
      captainLocation.label || "Captain",
      isCaptainStale
    );
    if (captainMarkerRef.current) {
      captainMarkerRef.current.setLatLng([
        captainLocation.lat,
        captainLocation.lng,
      ]);
      captainMarkerRef.current.setIcon(icon);
    } else {
      const marker = L.marker([captainLocation.lat, captainLocation.lng], {
        icon,
      });
      marker.addTo(map);
      captainMarkerRef.current = marker;
    }
  }, [captainLocation, isCaptainStale]);

  const handleRecenterMap = () => {
    const map = leafletMapRef.current;
    if (!map) return;
    const pts: L.LatLngExpression[] = [];
    if (pickup) pts.push([pickup.lat, pickup.lng]);
    if (destination) pts.push([destination.lat, destination.lng]);
    if (captainLocation) pts.push([captainLocation.lat, captainLocation.lng]);
    if (pts.length >= 2) {
      map.fitBounds(L.latLngBounds(pts), { padding: [48, 48], maxZoom: 15 });
    } else if (pts.length === 1) {
      map.setView(pts[0], 15, { animate: true });
    }
  };

  const handleLocateMeClick = async () => {
    setLocating(true);
    try {
      const reading = await getAccurateCurrentPosition({
        desiredAccuracyMeters: 35,
        maxWaitMs: 6000,
      });
      onLocateMe?.(reading.lat, reading.lng, reading.accuracy);
    } catch (err) {
      toast.error(
        "Could not detect exact GPS location",
        err instanceof Error
          ? err.message
          : "Please search your pickup address or drag the pickup pin."
      );
    } finally {
      setLocating(false);
    }
  };

  return (
    <div
      className={cn(
        "relative w-full max-w-full overflow-hidden rounded-2xl border border-surface-border bg-slate-100 shadow-card",
        heightClassName,
        className
      )}
    >
      <div
        ref={mapContainerRef}
        className={cn("h-full w-full z-0", selectMode && "cursor-crosshair")}
      />

      {/* Top-Right Status Pills */}
      <div className="pointer-events-none absolute right-2.5 top-2.5 z-[400] flex max-w-[calc(100%-4.5rem)] flex-col items-end gap-1.5 sm:right-3 sm:top-3">
        <div className="hidden items-center gap-1.5 rounded-full border border-surface-border bg-white/95 px-3 py-1 text-[11px] font-semibold text-text-primary shadow-sm backdrop-blur sm:flex">
          <Layers className="h-3.5 w-3.5 text-brand-500" />
          <span>OpenStreetMap / Leaflet</span>
        </div>

        {!captainLocation && nearbyCaptains.length > 0 && (
          <div className="flex items-center gap-1.5 rounded-full border border-green-200 bg-green-50/95 px-2.5 py-1 text-[11px] font-semibold text-green-800 shadow-sm">
            <Bike className="h-3.5 w-3.5" />
            <span>
              {nearbyCaptains.length} nearby{" "}
              {nearbyCaptains.length === 1 ? "captain" : "captains"}
            </span>
          </div>
        )}

        {captainLocation && isCaptainStale && (
          <div className="flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50/95 px-2.5 py-1 text-[11px] font-semibold text-amber-900 shadow-sm">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
            <span>Captain GPS update delayed (stale)</span>
          </div>
        )}
      </div>

      {/* Tile Config / Route Status Overlay */}
      {(tileConfig.warning || routeLoading || routeError) && (
        <div className="pointer-events-none absolute left-14 top-3 z-[400] flex max-w-[280px] flex-col gap-1.5">
          {routeLoading && (
            <div className="flex items-center gap-1.5 rounded-lg border border-brand-200 bg-white/95 px-2.5 py-1.5 text-[11px] font-semibold text-brand-700 shadow-sm">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Calculating bike road route...</span>
            </div>
          )}
          {routeError && (
            <div className="flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50/95 px-2.5 py-1.5 text-[11px] font-medium text-red-800 shadow-sm">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span>{routeError}</span>
            </div>
          )}
          {tileConfig.warning && (
            <div className="flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50/95 px-2.5 py-1.5 text-[11px] font-medium text-amber-900 shadow-sm">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
              <span>{tileConfig.warning}</span>
            </div>
          )}
        </div>
      )}

      {/* Map Action Controls (Bottom Right, above attribution) */}
      <div className="absolute bottom-8 right-2.5 z-[400] flex items-center gap-1.5 sm:bottom-7 sm:right-3 sm:gap-2">
        {(pickup || destination || captainLocation) && (
          <button
            type="button"
            onClick={handleRecenterMap}
            title="Fit route & markers in view"
            className="inline-flex items-center gap-1.5 rounded-full border border-surface-border bg-white px-2.5 py-1.5 text-xs font-semibold text-text-primary shadow-hover transition-colors hover:bg-surface-secondary sm:px-3 sm:py-2"
          >
            <LocateFixed className="h-3.5 w-3.5 text-slate-700" />
            <span className="hidden sm:inline">Re-center</span>
          </button>
        )}

        <button
          type="button"
          onClick={handleLocateMeClick}
          disabled={locating}
          title="Use my current GPS location"
          className="inline-flex items-center gap-1.5 rounded-full border border-surface-border bg-white px-3 py-1.5 text-xs font-semibold text-text-primary shadow-hover transition-colors hover:bg-brand-50 hover:text-brand-600 disabled:opacity-60 sm:px-3.5 sm:py-2"
        >
          {locating ? (
            <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
          ) : (
            <Crosshair className="h-4 w-4 text-brand-500" />
          )}
          <span>Locate Me</span>
        </button>
      </div>

      {/* Select Mode Hint */}
      {selectMode ? (
        <div className="pointer-events-none absolute bottom-7 left-3 z-[400] flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900/90 px-3 py-2 text-xs font-medium text-white shadow-lg">
          <MapPin className="h-3.5 w-3.5 text-brand-400" />
          <span>
            Tap map to set{" "}
            <strong className="capitalize">{selectMode}</strong> location
          </span>
        </div>
      ) : onMapSelect ? (
        <div className="pointer-events-none hidden sm:flex absolute bottom-7 left-3 z-[400] items-center gap-1.5 rounded-xl border border-surface-border bg-white/95 px-2.5 py-1.5 text-[11px] font-medium text-text-secondary shadow-sm backdrop-blur">
          <MapPin className="h-3.5 w-3.5 text-brand-500" />
          <span>Tap map for drop-off • Drag pins anytime</span>
        </div>
      ) : null}
    </div>
  );
}
