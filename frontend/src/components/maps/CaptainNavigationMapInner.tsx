"use client";

import * as React from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { AlertTriangle, Layers, LocateFixed } from "lucide-react";
import { CaptainActiveRide, CaptainRideOffer } from "@/types";
import { createMapPinIcon, resolveMapTileConfig } from "./tileConfig";
import { useMapsClientConfig } from "@/hooks/usePassenger";
import { cn } from "@/lib/utils";

export interface CaptainNavigationMapProps {
  captainLocation?: {
    lat: number;
    lng: number;
    accuracy?: number | null;
  } | null;
  activeRide?: CaptainActiveRide | null;
  offers?: CaptainRideOffer[];
  routeCoordinates?: number[][] | null; // Live navigation leg from captain -> pickup or dropoff
  heightClassName?: string;
  className?: string;
}

function createCaptainBikeIcon() {
  return L.divIcon({
    className: "reisen-captain-self-pin",
    html: `<div style="transform:translate(-50%,-50%);width:30px;height:30px;border-radius:9999px;background:#2563eb;color:#fff;border:3px solid #fff;display:flex;align-items:center;justify-content:center;font-size:15px;box-shadow:0 2px 8px rgba(0,0,0,0.35);">🛵</div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

export default function CaptainNavigationMapInner({
  captainLocation,
  activeRide,
  offers = [],
  routeCoordinates,
  heightClassName = "h-[300px] sm:h-[360px]",
  className,
}: CaptainNavigationMapProps) {
  const containerRef = React.useRef<HTMLDivElement | null>(null);
  const mapRef = React.useRef<L.Map | null>(null);
  const tileLayerRef = React.useRef<L.TileLayer | null>(null);
  const routeLayerRef = React.useRef<L.LayerGroup | null>(null);
  const pinsLayerRef = React.useRef<L.LayerGroup | null>(null);
  const captainMarkerRef = React.useRef<L.Marker | null>(null);
  const accuracyCircleRef = React.useRef<L.Circle | null>(null);
  const lastFitRef = React.useRef<string>("");
  const initialLocationRef = React.useRef(captainLocation);

  const mapsConfigQuery = useMapsClientConfig();
  const tileConfig = React.useMemo(
    () => resolveMapTileConfig(mapsConfigQuery.data),
    [mapsConfigQuery.data]
  );

  // Initialize Leaflet map once
  React.useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const initialLoc = initialLocationRef.current;
    const initialCenter: [number, number] = initialLoc
      ? [initialLoc.lat, initialLoc.lng]
      : [12.9716, 77.5946];

    const map = L.map(containerRef.current, {
      center: initialCenter,
      zoom: 13,
      zoomControl: true,
    });

    routeLayerRef.current = L.layerGroup().addTo(map);
    pinsLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      routeLayerRef.current = null;
      pinsLayerRef.current = null;
      captainMarkerRef.current = null;
      accuracyCircleRef.current = null;
    };
  }, []);

  React.useEffect(() => {
    const map = mapRef.current;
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

  // Smoothly update Captain's own GPS marker + accuracy circle
  React.useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (!captainLocation) {
      if (captainMarkerRef.current) {
        map.removeLayer(captainMarkerRef.current);
        captainMarkerRef.current = null;
      }
      if (accuracyCircleRef.current) {
        map.removeLayer(accuracyCircleRef.current);
        accuracyCircleRef.current = null;
      }
      return;
    }

    if (captainMarkerRef.current) {
      captainMarkerRef.current.setLatLng([
        captainLocation.lat,
        captainLocation.lng,
      ]);
    } else {
      captainMarkerRef.current = L.marker(
        [captainLocation.lat, captainLocation.lng],
        { icon: createCaptainBikeIcon() }
      ).addTo(map);
    }

    if (captainLocation.accuracy && captainLocation.accuracy > 5) {
      const r = Math.min(captainLocation.accuracy, 500);
      if (accuracyCircleRef.current) {
        accuracyCircleRef.current.setLatLng([
          captainLocation.lat,
          captainLocation.lng,
        ]);
        accuracyCircleRef.current.setRadius(r);
      } else {
        accuracyCircleRef.current = L.circle(
          [captainLocation.lat, captainLocation.lng],
          {
            radius: r,
            color: "#2563eb",
            weight: 1,
            fillColor: "#3b82f6",
            fillOpacity: 0.12,
          }
        ).addTo(map);
      }
    }
  }, [captainLocation]);

  // Render active ride pins + offers + navigation route
  React.useEffect(() => {
    const map = mapRef.current;
    const routeLayer = routeLayerRef.current;
    const pinsLayer = pinsLayerRef.current;
    if (!map || !routeLayer || !pinsLayer) return;

    routeLayer.clearLayers();
    pinsLayer.clearLayers();

    const fitPts: L.LatLngExpression[] = [];
    if (captainLocation) {
      fitPts.push([captainLocation.lat, captainLocation.lng]);
    }

    if (activeRide) {
      fitPts.push([activeRide.pickup_latitude, activeRide.pickup_longitude]);
      L.marker([activeRide.pickup_latitude, activeRide.pickup_longitude], {
        icon: createMapPinIcon("#16a34a", "Pickup"),
      }).addTo(pinsLayer);

      if (
        activeRide.status === "IN_PROGRESS" ||
        activeRide.status === "CAPTAIN_ARRIVED"
      ) {
        fitPts.push([
          activeRide.destination_latitude,
          activeRide.destination_longitude,
        ]);
        L.marker(
          [activeRide.destination_latitude, activeRide.destination_longitude],
          { icon: createMapPinIcon("#f97316", "Drop-off") }
        ).addTo(pinsLayer);
      }

      const activeCoords =
        routeCoordinates && routeCoordinates.length >= 2
          ? routeCoordinates
          : activeRide.route_coordinates;
      if (activeCoords && activeCoords.length >= 2) {
        const line: L.LatLngExpression[] = activeCoords.map(([lat, lng]) => [
          lat,
          lng,
        ]);
        L.polyline(line, {
          color: activeRide.status === "IN_PROGRESS" ? "#f97316" : "#2563eb",
          weight: 4.5,
          opacity: 0.92,
        }).addTo(routeLayer);
        line.forEach((pt) => fitPts.push(pt));
      }
    } else if (offers.length > 0) {
      offers.forEach((offer, idx) => {
        fitPts.push([offer.pickup_latitude, offer.pickup_longitude]);
        L.marker([offer.pickup_latitude, offer.pickup_longitude], {
          icon: createMapPinIcon("#f97316", `Offer #${idx + 1}`),
        })
          .bindTooltip(
            `${offer.pickup_address} → ${offer.destination_address} (${offer.estimated_distance_km} km)`
          )
          .addTo(pinsLayer);
      });
    }

    const fitSig = activeRide
      ? `ride:${activeRide.ride_id}:${activeRide.status}:${
          routeCoordinates?.length ?? 0
        }`
      : offers.length > 0
      ? `offers:${offers.map((o) => o.request_id).join(",")}`
      : captainLocation
      ? "cap_initial"
      : "";

    if (fitSig && fitSig !== lastFitRef.current) {
      lastFitRef.current = fitSig;
      if (fitPts.length >= 2) {
        map.fitBounds(L.latLngBounds(fitPts), { padding: [40, 40], maxZoom: 15 });
      } else if (fitPts.length === 1) {
        map.setView(fitPts[0], 14, { animate: true });
      }
    }
  }, [activeRide, offers, routeCoordinates, captainLocation]);

  const handleRecenter = () => {
    const map = mapRef.current;
    if (!map) return;
    if (captainLocation) {
      map.setView([captainLocation.lat, captainLocation.lng], 15, {
        animate: true,
      });
    } else if (activeRide) {
      map.fitBounds(
        L.latLngBounds([
          [activeRide.pickup_latitude, activeRide.pickup_longitude],
          [activeRide.destination_latitude, activeRide.destination_longitude],
        ]),
        { padding: [40, 40], maxZoom: 15 }
      );
    }
  };

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-2xl border border-surface-border bg-slate-100 shadow-card",
        heightClassName,
        className
      )}
    >
      <div ref={containerRef} className="h-full w-full z-0" />

      <div className="pointer-events-none absolute right-3 top-3 z-[400] flex items-center gap-1.5 rounded-full border border-surface-border bg-white/95 px-3 py-1 text-[11px] font-semibold text-text-primary shadow-sm backdrop-blur">
        <Layers className="h-3.5 w-3.5 text-brand-500" />
        <span>OpenStreetMap / Leaflet</span>
      </div>

      {tileConfig.warning && (
        <div className="pointer-events-none absolute left-14 top-3 z-[400] flex max-w-[260px] items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50/95 px-2.5 py-1.5 text-[11px] font-medium text-amber-900 shadow-sm">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
          <span>{tileConfig.warning}</span>
        </div>
      )}

      {(captainLocation || activeRide) && (
        <button
          type="button"
          onClick={handleRecenter}
          className="absolute bottom-6 right-3 z-[400] inline-flex items-center gap-1.5 rounded-full border border-surface-border bg-white px-3 py-1.5 text-xs font-semibold text-text-primary shadow-hover hover:bg-surface-secondary"
        >
          <LocateFixed className="h-3.5 w-3.5 text-brand-500" />
          <span>Center</span>
        </button>
      )}
    </div>
  );
}
