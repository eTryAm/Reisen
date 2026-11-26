"use client";

import * as React from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { RotateCcw, Trash2, Check, Layers, AlertTriangle } from "lucide-react";
import { ServiceZone, ZoneCaptainAvailability } from "@/types";
import { extractZoneRing, getCityCenter } from "./CityCenterHelper";
import { createMapPinIcon, resolveMapTileConfig } from "./tileConfig";
import { useMapsClientConfig } from "@/hooks/usePassenger";
import { cn } from "@/lib/utils";

export interface MapPinPoint {
  lat: number;
  lng: number;
  label?: string;
}

export interface ServiceZoneMapProps {
  cityNameOrSlug?: string | null;
  zones: ServiceZone[];
  selectedZoneId?: string | null;
  onSelectZone?: (zone: ServiceZone) => void;
  captainAvailability?: ZoneCaptainAvailability[];
  /** Interactive polygon drawing/editing */
  drawMode?: boolean;
  draftCoordinates?: number[][]; // [[lng, lat], ...]
  onDraftChange?: (coords: number[][]) => void;
  onFinishPolygon?: (coords: number[][]) => void;
  /** Test Coverage / Trip Pin mode */
  pinMode?: "coverage" | "pickup" | "dropoff" | null;
  onMapPinClick?: (lat: number, lng: number) => void;
  coveragePin?: MapPinPoint | null;
  pickupPin?: MapPinPoint | null;
  dropoffPin?: MapPinPoint | null;
  heightClassName?: string;
  className?: string;
}

function getZoneStyle(zone: ServiceZone, isSelected: boolean): L.PathOptions {
  if (!zone.is_active) {
    return {
      color: "#64748b",
      fillColor: "#64748b",
      fillOpacity: isSelected ? 0.25 : 0.12,
      weight: isSelected ? 3 : 2,
      dashArray: "6, 6",
    };
  }
  const colorByType: Record<string, string> = {
    standard: "#f97316",
    airport: "#2563eb",
    restricted: "#dc2626",
  };
  const color = colorByType[zone.zone_type] || "#f97316";
  return {
    color,
    fillColor: color,
    fillOpacity: isSelected ? 0.36 : 0.2,
    weight: isSelected ? 3.5 : 2,
  };
}

function createVertexIcon(index: number) {
  return L.divIcon({
    className: "reisen-vertex-marker",
    html: `<div style="width:24px;height:24px;border-radius:9999px;background:#f97316;color:#fff;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);cursor:grab;">${
      index + 1
    }</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

export default function ServiceZoneMapInner({
  cityNameOrSlug,
  zones,
  selectedZoneId,
  onSelectZone,
  captainAvailability,
  drawMode = false,
  draftCoordinates = [],
  onDraftChange,
  onFinishPolygon,
  pinMode = null,
  onMapPinClick,
  coveragePin,
  pickupPin,
  dropoffPin,
  heightClassName = "h-[460px]",
  className,
}: ServiceZoneMapProps) {
  const mapContainerRef = React.useRef<HTMLDivElement | null>(null);
  const leafletMapRef = React.useRef<L.Map | null>(null);
  const tileLayerRef = React.useRef<L.TileLayer | null>(null);
  const zonesLayerRef = React.useRef<L.LayerGroup | null>(null);
  const draftLayerRef = React.useRef<L.LayerGroup | null>(null);
  const pinsLayerRef = React.useRef<L.LayerGroup | null>(null);

  const mapsConfigQuery = useMapsClientConfig();
  const tileConfig = React.useMemo(
    () => resolveMapTileConfig(mapsConfigQuery.data),
    [mapsConfigQuery.data]
  );

  // Refs for latest callbacks inside Leaflet map click handler
  const initialCityRef = React.useRef(cityNameOrSlug);
  const drawModeRef = React.useRef(drawMode);
  const pinModeRef = React.useRef(pinMode);
  const draftRef = React.useRef(draftCoordinates);
  const onDraftChangeRef = React.useRef(onDraftChange);
  const onMapPinClickRef = React.useRef(onMapPinClick);

  drawModeRef.current = drawMode;
  pinModeRef.current = pinMode;
  draftRef.current = draftCoordinates;
  onDraftChangeRef.current = onDraftChange;
  onMapPinClickRef.current = onMapPinClick;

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
    const draftLayer = L.layerGroup().addTo(map);
    const pinsLayer = L.layerGroup().addTo(map);

    map.on("click", (e: L.LeafletMouseEvent) => {
      const lat = Number(e.latlng.lat.toFixed(6));
      const lng = Number(e.latlng.lng.toFixed(6));

      if (drawModeRef.current) {
        const next = [...draftRef.current, [lng, lat]];
        onDraftChangeRef.current?.(next);
        return;
      }

      if (pinModeRef.current) {
        onMapPinClickRef.current?.(lat, lng);
      }
    });

    leafletMapRef.current = map;
    zonesLayerRef.current = zonesLayer;
    draftLayerRef.current = draftLayer;
    pinsLayerRef.current = pinsLayer;

    return () => {
      map.remove();
      leafletMapRef.current = null;
      tileLayerRef.current = null;
      zonesLayerRef.current = null;
      draftLayerRef.current = null;
      pinsLayerRef.current = null;
    };
  }, []);

  // Attach/update configured OSM tile layer cleanly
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

  // Re-center when city changes
  React.useEffect(() => {
    const map = leafletMapRef.current;
    if (!map) return;
    const center = getCityCenter(cityNameOrSlug);
    map.setView([center.lat, center.lng], center.zoom, { animate: true });
  }, [cityNameOrSlug]);

  // Render Leaflet zone polygons
  React.useEffect(() => {
    const map = leafletMapRef.current;
    const zonesLayer = zonesLayerRef.current;
    if (!map || !zonesLayer) return;

    zonesLayer.clearLayers();
    const boundsPoints: L.LatLngExpression[] = [];

    zones.forEach((zone) => {
      const ring = extractZoneRing(zone.coordinates, zone.geojson);
      if (ring.length < 3) return;

      const latLngs: L.LatLngExpression[] = ring.map(([lng, lat]) => [lat, lng]);
      latLngs.forEach((pt) => boundsPoints.push(pt));

      const isSelected = zone.id === selectedZoneId;
      const style = getZoneStyle(zone, isSelected);
      const polygon = L.polygon(latLngs, style);

      const avail = captainAvailability?.find((a) => a.zone_id === zone.id);
      const hours =
        zone.operating_hours_start && zone.operating_hours_end
          ? `${zone.operating_hours_start} – ${zone.operating_hours_end}`
          : "24/7";

      const popupHtml = `
        <div style="min-width:190px;font-family:Inter,sans-serif;font-size:12px;line-height:1.45;">
          <div style="font-weight:700;font-size:13px;color:#0f172a;margin-bottom:4px;">${zone.name}</div>
          <div style="display:flex;gap:6px;margin-bottom:6px;">
            <span style="background:#f1f5f9;padding:1px 6px;border-radius:9999px;font-weight:600;text-transform:capitalize;">${zone.zone_type}</span>
            <span style="background:${zone.is_active ? "#dcfce7" : "#f1f5f9"};color:${
        zone.is_active ? "#166534" : "#475569"
      };padding:1px 6px;border-radius:9999px;font-weight:600;">${
        zone.is_active ? "Active" : "Inactive"
      }</span>
          </div>
          <div style="color:#475569;">Pickup: <strong>${
            zone.allows_pickup ? "Yes" : "No"
          }</strong> &bull; Dropoff: <strong>${
        zone.allows_dropoff ? "Yes" : "No"
      }</strong></div>
          <div style="color:#475569;">Hours: <strong>${hours}</strong></div>
          ${
            avail
              ? `<div style="margin-top:4px;padding-top:4px;border-top:1px solid #e2e8f0;color:#0f172a;">Captains: <strong>${avail.available_captains}</strong> avail / ${avail.online_captains} online</div>`
              : ""
          }
        </div>
      `;

      polygon.bindPopup(popupHtml);
      polygon.bindTooltip(zone.name, { sticky: true });
      polygon.on("click", () => {
        onSelectZone?.(zone);
      });

      polygon.addTo(zonesLayer);
    });

    if (boundsPoints.length > 0 && !drawMode && draftCoordinates.length === 0) {
      map.fitBounds(L.latLngBounds(boundsPoints), {
        padding: [28, 28],
        maxZoom: 13,
      });
    }
  }, [
    zones,
    selectedZoneId,
    captainAvailability,
    onSelectZone,
    drawMode,
    draftCoordinates.length,
  ]);

  // Render Leaflet Draft Polygon + Draggable Numbered Vertex Markers
  React.useEffect(() => {
    const draftLayer = draftLayerRef.current;
    if (!draftLayer) return;

    draftLayer.clearLayers();
    if (draftCoordinates.length === 0) return;

    const latLngs: L.LatLngExpression[] = draftCoordinates.map(([lng, lat]) => [
      lat,
      lng,
    ]);

    if (latLngs.length >= 3) {
      L.polygon(latLngs, {
        color: "#ea580c",
        fillColor: "#f97316",
        fillOpacity: 0.28,
        weight: 2.5,
        dashArray: "5, 5",
      }).addTo(draftLayer);
    } else if (latLngs.length >= 2) {
      L.polyline(latLngs, {
        color: "#ea580c",
        weight: 2.5,
        dashArray: "5, 5",
      }).addTo(draftLayer);
    }

    if (drawMode) {
      draftCoordinates.forEach(([lng, lat], idx) => {
        const marker = L.marker([lat, lng], {
          icon: createVertexIcon(idx),
          draggable: true,
        });

        marker.bindTooltip(
          `Vertex #${idx + 1} (drag to move, click to remove)`,
          { direction: "top" }
        );

        marker.on("dragend", () => {
          const pos = marker.getLatLng();
          const updated = draftCoordinates.map((pt, i) =>
            i === idx
              ? [Number(pos.lng.toFixed(6)), Number(pos.lat.toFixed(6))]
              : pt
          );
          onDraftChange?.(updated);
        });

        marker.on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          const updated = draftCoordinates.filter((_, i) => i !== idx);
          onDraftChange?.(updated);
        });

        marker.addTo(draftLayer);
      });
    }
  }, [draftCoordinates, drawMode, onDraftChange]);

  // Render Coverage / Pickup / Dropoff Test Pins
  React.useEffect(() => {
    const pinsLayer = pinsLayerRef.current;
    if (!pinsLayer) return;
    pinsLayer.clearLayers();

    if (coveragePin) {
      L.marker([coveragePin.lat, coveragePin.lng], {
        icon: createMapPinIcon("#0f172a", coveragePin.label || "Coverage Pin"),
      }).addTo(pinsLayer);
    }
    if (pickupPin) {
      L.marker([pickupPin.lat, pickupPin.lng], {
        icon: createMapPinIcon("#16a34a", pickupPin.label || "Pickup"),
      }).addTo(pinsLayer);
    }
    if (dropoffPin) {
      L.marker([dropoffPin.lat, dropoffPin.lng], {
        icon: createMapPinIcon("#f97316", dropoffPin.label || "Drop-off"),
      }).addTo(pinsLayer);
    }
  }, [coveragePin, pickupPin, dropoffPin]);

  const handleUndo = () => {
    if (draftCoordinates.length === 0) return;
    onDraftChange?.(draftCoordinates.slice(0, -1));
  };

  const handleClear = () => {
    onDraftChange?.([]);
  };

  const handleFinish = () => {
    if (draftCoordinates.length < 3) return;
    const closed = [...draftCoordinates];
    const first = closed[0];
    const last = closed[closed.length - 1];
    if (first[0] !== last[0] || first[1] !== last[1]) {
      closed.push([first[0], first[1]]);
    }
    onFinishPolygon?.(closed);
  };

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-2xl border border-surface-border bg-slate-100",
        heightClassName,
        className
      )}
    >
      {/* Map Container */}
      <div
        ref={mapContainerRef}
        className={cn(
          "h-full w-full z-0",
          (drawMode || pinMode) && "cursor-crosshair"
        )}
      />

      {/* Active Engine Badge */}
      <div className="pointer-events-none absolute right-3 top-3 z-[400] flex items-center gap-1.5 rounded-full border border-surface-border bg-white/95 px-3 py-1 text-[11px] font-semibold text-text-primary shadow-sm backdrop-blur">
        <Layers className="h-3.5 w-3.5 text-brand-500" />
        <span>OpenStreetMap / Leaflet</span>
      </div>

      {tileConfig.warning && (
        <div className="pointer-events-none absolute left-3 top-3 z-[400] flex max-w-[260px] items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50/95 px-2.5 py-1.5 text-[11px] font-medium text-amber-900 shadow-sm">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
          <span>{tileConfig.warning}</span>
        </div>
      )}

      {/* Draw Controls Overlay */}
      {drawMode && (
        <div className="absolute bottom-3 left-3 right-3 z-[400] flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-200 bg-white/95 p-2.5 shadow-card backdrop-blur">
          <div className="flex items-center gap-2 text-xs font-medium text-text-primary">
            <span className="inline-flex h-2 w-2 rounded-full bg-brand-500 animate-pulse" />
            <span>
              Click map to add vertices ({draftCoordinates.length} points)
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={handleUndo}
              disabled={draftCoordinates.length === 0}
              className="inline-flex items-center gap-1 rounded-lg border border-surface-border bg-white px-2.5 py-1.5 text-xs font-medium text-text-primary hover:bg-surface-secondary disabled:opacity-40"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Undo Point
            </button>
            <button
              type="button"
              onClick={handleClear}
              disabled={draftCoordinates.length === 0}
              className="inline-flex items-center gap-1 rounded-lg border border-surface-border bg-white px-2.5 py-1.5 text-xs font-medium text-status-error hover:bg-red-50 disabled:opacity-40"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear
            </button>
            <button
              type="button"
              onClick={handleFinish}
              disabled={draftCoordinates.length < 3}
              className="inline-flex items-center gap-1 rounded-lg bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-600 disabled:opacity-40"
            >
              <Check className="h-3.5 w-3.5" />
              Finish Polygon
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
