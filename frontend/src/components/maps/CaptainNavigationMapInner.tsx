"use client";

import * as React from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { AlertTriangle, Layers, LocateFixed, Navigation } from "lucide-react";
import { CaptainActiveRide, CaptainRideOffer } from "@/types";
import { createMapPinIcon, resolveMapTileConfig } from "./tileConfig";
import { useMapsClientConfig } from "@/hooks/usePassenger";
import { cn, formatDistance, formatDuration } from "@/lib/utils";

export interface CaptainNavigationMapProps {
  captainLocation?: {
    lat: number;
    lng: number;
    accuracy?: number | null;
  } | null;
  activeRide?: CaptainActiveRide | null;
  offers?: CaptainRideOffer[];
  selectedOfferId?: string | null;
  routeCoordinates?: number[][] | null; // Live navigation leg from captain -> pickup or dropoff
  remainingDistanceKm?: number | null;
  remainingDurationMinutes?: number | null;
  heightClassName?: string;
  className?: string;
}

function createCaptainBikeIcon() {
  return L.divIcon({
    className: "reisen-captain-self-pin",
    html: `<div style="transform:translate(-50%,-50%);width:32px;height:32px;border-radius:9999px;background:#2563eb;color:#fff;border:3px solid #fff;display:flex;align-items:center;justify-content:center;font-size:16px;box-shadow:0 2px 10px rgba(37,99,235,0.45);">🛵</div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

export default function CaptainNavigationMapInner({
  captainLocation,
  activeRide,
  offers = [],
  selectedOfferId,
  routeCoordinates,
  remainingDistanceKm,
  remainingDurationMinutes,
  heightClassName = "h-[320px] sm:h-[380px]",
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
  const [followGps, setFollowGps] = React.useState(true);
  const followGpsRef = React.useRef(followGps);
  followGpsRef.current = followGps;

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
      : [22.7196, 75.8577];

    const map = L.map(containerRef.current, {
      center: initialCenter,
      zoom: initialLoc ? 14 : 12,
      zoomControl: true,
    });

    map.on("dragstart", () => {
      if (followGpsRef.current) {
        setFollowGps(false);
      }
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

  // Smoothly update Captain's own GPS marker + follow camera when active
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

    if (followGpsRef.current && activeRide) {
      map.panTo([captainLocation.lat, captainLocation.lng], {
        animate: true,
        duration: 0.6,
      });
    }
  }, [captainLocation, activeRide]);

  // Render active ride dual-leg roadmap + offer route previews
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
      fitPts.push([
        activeRide.destination_latitude,
        activeRide.destination_longitude,
      ]);

      L.marker([activeRide.pickup_latitude, activeRide.pickup_longitude], {
        icon: createMapPinIcon("#16a34a", "Pickup"),
      })
        .bindTooltip(`Pickup: ${activeRide.pickup_address}`)
        .addTo(pinsLayer);

      L.marker(
        [activeRide.destination_latitude, activeRide.destination_longitude],
        { icon: createMapPinIcon("#f97316", "Drop-off") }
      )
        .bindTooltip(`Drop-off: ${activeRide.destination_address}`)
        .addTo(pinsLayer);

      if (activeRide.status === "IN_PROGRESS") {
        // Active Navigation Leg: Captain -> Drop-off (bold saffron orange)
        const liveDropCoords =
          routeCoordinates && routeCoordinates.length >= 2
            ? routeCoordinates
            : activeRide.route_coordinates;
        if (liveDropCoords && liveDropCoords.length >= 2) {
          const line: L.LatLngExpression[] = liveDropCoords.map(([lat, lng]) => [
            lat,
            lng,
          ]);
          L.polyline(line, {
            color: "#ffffff",
            weight: 8,
            opacity: 0.75,
          }).addTo(routeLayer);
          L.polyline(line, {
            color: "#f97316",
            weight: 5,
            opacity: 0.96,
          }).addTo(routeLayer);
          line.forEach((pt) => fitPts.push(pt));
        }
      } else {
        // Phase 1: Upcoming trip preview (Pickup -> Drop-off) dashed orange
        if (
          activeRide.route_coordinates &&
          activeRide.route_coordinates.length >= 2
        ) {
          const tripLine: L.LatLngExpression[] =
            activeRide.route_coordinates.map(([lat, lng]) => [lat, lng]);
          L.polyline(tripLine, {
            color: "#f97316",
            weight: 3.5,
            opacity: 0.7,
            dashArray: "7, 7",
          }).addTo(routeLayer);
          tripLine.forEach((pt) => fitPts.push(pt));
        }

        // Active Approach Leg: Captain -> Pickup (bold blue road path)
        if (routeCoordinates && routeCoordinates.length >= 2) {
          const approachLine: L.LatLngExpression[] = routeCoordinates.map(
            ([lat, lng]) => [lat, lng]
          );
          L.polyline(approachLine, {
            color: "#ffffff",
            weight: 8,
            opacity: 0.8,
          }).addTo(routeLayer);
          L.polyline(approachLine, {
            color: "#2563eb",
            weight: 5,
            opacity: 0.96,
          }).addTo(routeLayer);
          approachLine.forEach((pt) => fitPts.push(pt));
        }
      }
    } else if (offers.length > 0) {
      const previewOffer =
        offers.find((o) => o.request_id === selectedOfferId) ?? offers[0];

      offers.forEach((offer, idx) => {
        fitPts.push([offer.pickup_latitude, offer.pickup_longitude]);
        L.marker([offer.pickup_latitude, offer.pickup_longitude], {
          icon: createMapPinIcon(
            offer.request_id === previewOffer.request_id ? "#16a34a" : "#64748b",
            offers.length === 1 ? "Pickup" : `Offer #${idx + 1}`
          ),
        })
          .bindTooltip(
            `Pickup: ${offer.pickup_address} → ${offer.destination_address} (${offer.estimated_distance_km} km)`
          )
          .addTo(pinsLayer);
      });

      if (previewOffer) {
        fitPts.push([
          previewOffer.destination_latitude,
          previewOffer.destination_longitude,
        ]);
        L.marker(
          [previewOffer.destination_latitude, previewOffer.destination_longitude],
          { icon: createMapPinIcon("#f97316", "Drop-off") }
        )
          .bindTooltip(`Drop-off: ${previewOffer.destination_address}`)
          .addTo(pinsLayer);

        if (
          previewOffer.route_coordinates &&
          previewOffer.route_coordinates.length >= 2
        ) {
          const tripLine: L.LatLngExpression[] =
            previewOffer.route_coordinates.map(([lat, lng]) => [lat, lng]);
          L.polyline(tripLine, {
            color: "#f97316",
            weight: 4.5,
            opacity: 0.9,
          }).addTo(routeLayer);
          tripLine.forEach((pt) => fitPts.push(pt));
        } else {
          L.polyline(
            [
              [previewOffer.pickup_latitude, previewOffer.pickup_longitude],
              [
                previewOffer.destination_latitude,
                previewOffer.destination_longitude,
              ],
            ],
            { color: "#f97316", weight: 3.5, dashArray: "6, 6", opacity: 0.85 }
          ).addTo(routeLayer);
        }

        if (captainLocation) {
          L.polyline(
            [
              [captainLocation.lat, captainLocation.lng],
              [previewOffer.pickup_latitude, previewOffer.pickup_longitude],
            ],
            { color: "#2563eb", weight: 3, dashArray: "5, 6", opacity: 0.75 }
          ).addTo(routeLayer);
        }
      }
    }

    const fitSig = activeRide
      ? `ride:${activeRide.ride_id}:${activeRide.status}:${
          routeCoordinates && routeCoordinates.length >= 2 ? "hasNav" : "noNav"
        }`
      : offers.length > 0
      ? `offers:${offers.map((o) => o.request_id).join(",")}:${selectedOfferId ?? ""}`
      : captainLocation
      ? "cap_initial"
      : "";

    if (fitSig && fitSig !== lastFitRef.current) {
      lastFitRef.current = fitSig;
      if (fitPts.length >= 2) {
        map.fitBounds(L.latLngBounds(fitPts), { padding: [44, 44], maxZoom: 15 });
      } else if (fitPts.length === 1) {
        map.setView(fitPts[0], 14, { animate: true });
      }
    }
  }, [activeRide, offers, selectedOfferId, routeCoordinates, captainLocation]);

  const handleRecenter = () => {
    const map = mapRef.current;
    if (!map) return;
    setFollowGps(true);
    if (captainLocation && activeRide) {
      const target: [number, number] =
        activeRide.status === "IN_PROGRESS"
          ? [activeRide.destination_latitude, activeRide.destination_longitude]
          : [activeRide.pickup_latitude, activeRide.pickup_longitude];
      map.fitBounds(
        L.latLngBounds([
          [captainLocation.lat, captainLocation.lng],
          target,
        ]),
        { padding: [48, 48], maxZoom: 16 }
      );
    } else if (captainLocation) {
      map.setView([captainLocation.lat, captainLocation.lng], 15, {
        animate: true,
      });
    } else if (activeRide) {
      map.fitBounds(
        L.latLngBounds([
          [activeRide.pickup_latitude, activeRide.pickup_longitude],
          [activeRide.destination_latitude, activeRide.destination_longitude],
        ]),
        { padding: [44, 44], maxZoom: 15 }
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
        <span>Live Roadmap</span>
      </div>

      {activeRide && (
        <div className="pointer-events-none absolute left-3 bottom-3 z-[400] flex flex-wrap items-center gap-2 rounded-xl border border-surface-border bg-slate-950/90 px-3 py-2 text-[11px] font-medium text-white shadow-lg backdrop-blur">
          <Navigation className="h-3.5 w-3.5 text-brand-400" />
          <span>
            {activeRide.status === "IN_PROGRESS"
              ? "Orange Line: Route to Drop-off"
              : "Blue: To Pickup • Dashed Orange: Trip"}
          </span>
          {remainingDistanceKm != null && remainingDurationMinutes != null && (
            <span className="rounded bg-white/15 px-1.5 py-0.5 font-bold text-brand-300">
              {formatDistance(remainingDistanceKm)} •{" "}
              {formatDuration(remainingDurationMinutes)}
            </span>
          )}
        </div>
      )}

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
          className={cn(
            "absolute bottom-3 right-3 z-[400] inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold shadow-hover transition-colors",
            followGps && activeRide
              ? "border-brand-500 bg-brand-500 text-white"
              : "border-surface-border bg-white text-text-primary hover:bg-surface-secondary"
          )}
        >
          <LocateFixed className="h-3.5 w-3.5" />
          <span>{followGps && activeRide ? "Following GPS" : "Re-center"}</span>
        </button>
      )}
    </div>
  );
}
