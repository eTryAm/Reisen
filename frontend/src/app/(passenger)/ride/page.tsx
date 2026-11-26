"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bike,
  Briefcase,
  Clock,
  Crosshair,
  Home,
  KeyRound,
  MapPin,
  Navigation,
  Phone,
  Radio,
  Search,
  Share2,
  ShieldAlert,
  Star,
  Tag,
  User,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { FareDisplay } from "@/components/shared/FareDisplay";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { SOSModal } from "@/components/shared/SOSModal";
import {
  LatLngPoint,
  PassengerRideMap,
} from "@/components/maps/PassengerRideMap";
import {
  extractZoneRing,
  getCityCenter,
  getPolygonCentroid,
} from "@/components/maps/CityCenterHelper";
import {
  useActiveCities,
  useActiveZones,
  useGeocodeAddress,
  useNearbyCaptains,
  usePlacesAutocomplete,
  useRecentSearches,
  useRecordRecentSearch,
  useReverseGeocode,
  useSavedLocations,
} from "@/hooks/usePassenger";
import {
  useActiveRideRequest,
  useCancelRide,
  useCreateRide,
  useFareEstimate,
  useRateRide,
} from "@/hooks/useRides";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { apiClient } from "@/lib/api-client";
import {
  ActiveRideRequest,
  AutocompletePrediction,
  RideEstimate,
} from "@/types";
import { cn, formatDistance, formatDuration, formatINR } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

function useDebouncedValue<T>(value: T, delayMs = 300): T {
  const [debounced, setDebounced] = React.useState(value);
  React.useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return debounced;
}

function haversineMeters(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

const CITY_DEFAULT_PICKUPS: Record<string, LatLngPoint> = {
  bengaluru: {
    lat: 12.9784,
    lng: 77.6408,
    label: "Indiranagar 100 Ft Road, Bengaluru, Karnataka",
  },
  hyderabad: {
    lat: 17.4483,
    lng: 78.3812,
    label: "HITEC City Cyber Towers, Hyderabad, Telangana",
  },
};

export default function PassengerRidePage() {
  // Active cities & zones for coverage context
  const citiesQuery = useActiveCities();
  const activeCities = React.useMemo(
    () => citiesQuery.data ?? [],
    [citiesQuery.data]
  );
  const [selectedCitySlug, setSelectedCitySlug] = React.useState("bengaluru");
  const selectedCity = activeCities.find(
    (c) => c.slug === selectedCitySlug || c.name.toLowerCase() === selectedCitySlug
  );
  const zonesQuery = useActiveZones(selectedCity?.id);

  // Active booking check
  const activeRideQuery = useActiveRideRequest();
  const activeRide = activeRideQuery.data ?? null;

  // Saved locations & recent searches
  const savedLocationsQuery = useSavedLocations();
  const recentSearchesQuery = useRecentSearches();
  const recordRecentSearch = useRecordRecentSearch();

  // Maps autocomplete & geocoding
  const geocodeAddress = useGeocodeAddress();
  const reverseGeocode = useReverseGeocode();

  // Booking location state (default inside active Indiranagar zone)
  const [pickupPoint, setPickupPoint] = React.useState<LatLngPoint | null>(
    CITY_DEFAULT_PICKUPS.bengaluru
  );
  const [pickupText, setPickupText] = React.useState(
    CITY_DEFAULT_PICKUPS.bengaluru.label || ""
  );
  const [pickupFocused, setPickupFocused] = React.useState(false);

  const [destPoint, setDestPoint] = React.useState<LatLngPoint | null>(null);
  const [destText, setDestText] = React.useState("");
  const [destFocused, setDestFocused] = React.useState(false);

  const [selectMode, setSelectMode] = React.useState<"pickup" | "dropoff" | null>(
    null
  );
  const [detectingGps, setDetectingGps] = React.useState(false);
  const [userGpsLocation, setUserGpsLocation] = React.useState<{
    lat: number;
    lng: number;
    accuracy?: number;
  } | null>(null);

  const nearbyCaptainsQuery = useNearbyCaptains(
    pickupPoint?.lat,
    pickupPoint?.lng,
    !activeRide && Boolean(pickupPoint)
  );

  // Promo & estimate state
  const [promoInput, setPromoInput] = React.useState("");
  const [appliedPromo, setAppliedPromo] = React.useState<string | null>(null);
  const [estimate, setEstimate] = React.useState<RideEstimate | null>(null);
  const [routeError, setRouteError] = React.useState<string | null>(null);

  // Cancel, SOS & Rating modals
  const [cancelModalOpen, setCancelModalOpen] = React.useState(false);
  const [cancelReason, setCancelReason] = React.useState("");
  const [sosModalOpen, setSosModalOpen] = React.useState(false);
  const [completedSummary, setCompletedSummary] =
    React.useState<ActiveRideRequest | null>(null);
  const [ratingScore, setRatingScore] = React.useState(5);
  const [ratingComment, setRatingComment] = React.useState("");

  const fareEstimateMutation = useFareEstimate();
  const createRideMutation = useCreateRide();
  const cancelRideMutation = useCancelRide();
  const rateRideMutation = useRateRide();

  const lastActiveRef = React.useRef<ActiveRideRequest | null>(null);
  const passengerCancelledRef = React.useRef(false);
  const lastStageToastRef = React.useRef<string | null>(null);

  const handleTerminalRideState = React.useCallback(
    (latest: ActiveRideRequest) => {
      const dedupeKey = `${latest.id}:${latest.status}`;
      if (latest.status === "COMPLETED") {
        lastActiveRef.current = null;
        setCompletedSummary(latest);
        setRatingScore(5);
        setRatingComment("");
      } else if (latest.status === "CANCELLED_BY_CAPTAIN") {
        lastActiveRef.current = null;
        if (lastStageToastRef.current !== dedupeKey) {
          lastStageToastRef.current = dedupeKey;
          toast.warning(
            "Captain cancelled the ride",
            "You can request a new bike ride right away."
          );
        }
      } else if (latest.status === "CANCELLED_BY_ADMIN") {
        lastActiveRef.current = null;
        if (lastStageToastRef.current !== dedupeKey) {
          lastStageToastRef.current = dedupeKey;
          toast.warning(
            "Ride cancelled by administration",
            "An operations admin ended this ride. You can request a new ride anytime."
          );
        }
      } else if (
        latest.status === "EXPIRED" ||
        latest.status === "NO_CAPTAIN_AVAILABLE"
      ) {
        lastActiveRef.current = null;
        if (lastStageToastRef.current !== dedupeKey) {
          lastStageToastRef.current = dedupeKey;
          toast.warning(
            "No captain accepted in time",
            "Your ride request expired. Please request a bike ride again."
          );
        }
      }
    },
    []
  );

  const fetchCompletedOrCancelledDetails = React.useCallback(
    async (requestId: string) => {
      try {
        const latest = await apiClient.get<ActiveRideRequest>(
          `/rides/${requestId}`
        );
        handleTerminalRideState(latest);
      } catch {
        // Ignore transient lookup errors
      }
    },
    [handleTerminalRideState]
  );

  const notifyLiveStageToast = React.useCallback(
    (requestId: string, status: string, captainName?: string | null) => {
      const key = `${requestId}:${status}`;
      if (lastStageToastRef.current === key) return;
      lastStageToastRef.current = key;
      if (status === "CAPTAIN_ASSIGNED") {
        toast.success(
          "Captain assigned!",
          captainName
            ? `${captainName} accepted your ride.`
            : "A verified captain is assigned to your ride."
        );
      } else if (status === "CAPTAIN_ARRIVING") {
        toast.info("Captain is on the way to your pickup location.");
      } else if (status === "CAPTAIN_ARRIVED") {
        toast.success(
          "Captain arrived at pickup!",
          "Share your 4-digit Start-Ride PIN to begin the trip."
        );
      } else if (status === "IN_PROGRESS") {
        toast.success("Ride started!", "Have a safe trip with Reisen.");
      }
    },
    []
  );

  const { isConnected: wsConnected, sendJson } = useReisenSocket({
    enabled: true,
    onEvent: (ev) => {
      if (ev.type !== "ride_status_update" || !ev.request_id || !ev.status) {
        return;
      }
      const reqId = String(ev.request_id);
      const status = String(ev.status);
      if (
        status === "COMPLETED" ||
        status === "CANCELLED_BY_CAPTAIN" ||
        status === "CANCELLED_BY_ADMIN" ||
        status === "EXPIRED" ||
        status === "NO_CAPTAIN_AVAILABLE"
      ) {
        if (ev.ride && "passenger_id" in ev.ride) {
          handleTerminalRideState(ev.ride as ActiveRideRequest);
        } else {
          fetchCompletedOrCancelledDetails(reqId);
        }
      } else {
        const ridePayload =
          ev.ride && "passenger_id" in ev.ride
            ? (ev.ride as ActiveRideRequest)
            : null;
        notifyLiveStageToast(reqId, status, ridePayload?.captain?.full_name);
      }
    },
  });

  // Explicit authorized ride location subscription / unsubscription over WS
  const subscribedRideId = activeRide?.ride_id ?? null;
  React.useEffect(() => {
    if (!wsConnected || !subscribedRideId) return;
    sendJson({ type: "ride:location:subscribe", ride_id: subscribedRideId });
    return () => {
      sendJson({ type: "ride:location:unsubscribe", ride_id: subscribedRideId });
    };
  }, [wsConnected, subscribedRideId, sendJson]);

  // Show user's blue current-location dot automatically if permission is already granted
  React.useEffect(() => {
    if (typeof window === "undefined" || !navigator.geolocation) return;
    if (!navigator.permissions?.query) return;
    navigator.permissions
      .query({ name: "geolocation" })
      .then((perm) => {
        if (perm.state !== "granted") return;
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            setUserGpsLocation({
              lat: Number(pos.coords.latitude.toFixed(6)),
              lng: Number(pos.coords.longitude.toFixed(6)),
              accuracy: pos.coords.accuracy,
            });
          },
          () => {},
          { enableHighAccuracy: false, maximumAge: 60000, timeout: 6000 }
        );
      })
      .catch(() => {});
  }, []);

  React.useEffect(() => {
    if (activeRide) {
      lastActiveRef.current = activeRide;
      passengerCancelledRef.current = false;
      if (
        activeRide.status === "CAPTAIN_ASSIGNED" ||
        activeRide.status === "CAPTAIN_ARRIVING" ||
        activeRide.status === "CAPTAIN_ARRIVED" ||
        activeRide.status === "IN_PROGRESS"
      ) {
        notifyLiveStageToast(
          activeRide.id,
          activeRide.status,
          activeRide.captain?.full_name
        );
      }
      return;
    }
    const prev = lastActiveRef.current;
    if (prev && !activeRide && !passengerCancelledRef.current) {
      lastActiveRef.current = null;
      fetchCompletedOrCancelledDetails(prev.id);
    }
  }, [activeRide, fetchCompletedOrCancelledDetails, notifyLiveStageToast]);

  // Debounced autocomplete queries
  const debouncedPickup = useDebouncedValue(pickupText, 300);
  const debouncedDest = useDebouncedValue(destText, 300);

  const pickupAutocomplete = usePlacesAutocomplete(
    pickupFocused ? debouncedPickup : "",
    pickupPoint ? { lat: pickupPoint.lat, lng: pickupPoint.lng } : undefined
  );
  const destAutocomplete = usePlacesAutocomplete(
    destFocused ? debouncedDest : "",
    pickupPoint ? { lat: pickupPoint.lat, lng: pickupPoint.lng } : undefined
  );

  // Default city selection once loaded
  React.useEffect(() => {
    if (activeCities.length > 0 && !selectedCity) {
      setSelectedCitySlug(activeCities[0].slug);
    }
  }, [activeCities, selectedCity]);

  // Automatically recalculate road-based fare estimate when pickup, destination, or promo changes
  const { mutateAsync: runEstimate } = fareEstimateMutation;
  React.useEffect(() => {
    if (!pickupPoint || !destPoint || activeRide) {
      if (!destPoint) {
        setEstimate(null);
        setRouteError(null);
      }
      return;
    }

    if (
      haversineMeters(
        pickupPoint.lat,
        pickupPoint.lng,
        destPoint.lat,
        destPoint.lng
      ) < 50
    ) {
      setEstimate(null);
      setRouteError(
        "Pickup and destination locations must be at least 50 meters apart."
      );
      return;
    }

    let cancelled = false;
    setRouteError(null);
    runEstimate({
      pickup_latitude: pickupPoint.lat,
      pickup_longitude: pickupPoint.lng,
      destination_latitude: destPoint.lat,
      destination_longitude: destPoint.lng,
      promo_code: appliedPromo,
    })
      .then((res) => {
        if (cancelled) return;
        setEstimate(res);
        if (!res.is_serviceable && res.reason_code === "ROUTE_UNAVAILABLE") {
          setRouteError(res.validation_message);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setEstimate(null);
          setRouteError(
            extractApiErrorMessage(
              err,
              "Unable to calculate road route. Please adjust your pickup/drop-off points."
            )
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [pickupPoint, destPoint, appliedPromo, activeRide, runEstimate]);

  const resolvePredictionCoords = async (
    pred: AutocompletePrediction
  ): Promise<{ lat: number; lng: number; address: string } | null> => {
    if (pred.latitude != null && pred.longitude != null) {
      return {
        lat: pred.latitude,
        lng: pred.longitude,
        address: pred.description,
      };
    }
    try {
      const geo = await geocodeAddress.mutateAsync(pred.description);
      return {
        lat: geo.latitude,
        lng: geo.longitude,
        address: geo.formatted_address || pred.description,
      };
    } catch {
      toast.error("Location lookup failed", "Please choose another address or tap the map.");
      return null;
    }
  };

  const resolveTypedAddress = async (
    text: string,
    predictions: AutocompletePrediction[] | undefined,
    onSelectPrediction: (pred: AutocompletePrediction) => Promise<void>,
    onFallbackResolved: (point: LatLngPoint) => void
  ) => {
    const top = predictions?.[0];
    if (top) {
      await onSelectPrediction(top);
      return;
    }
    const query = text.trim();
    if (query.length < 2) return;
    try {
      const geo = await geocodeAddress.mutateAsync(query);
      const addr = geo.formatted_address || query;
      onFallbackResolved({ lat: geo.latitude, lng: geo.longitude, label: addr });
    } catch {
      toast.error("Location not found", "Pick an address from the suggestions or tap the map.");
    }
  };

  const handleSelectPickupPrediction = async (pred: AutocompletePrediction) => {
    setPickupFocused(false);
    const resolved = await resolvePredictionCoords(pred);
    if (!resolved) return;
    setPickupPoint({
      lat: resolved.lat,
      lng: resolved.lng,
      label: resolved.address,
    });
    setPickupText(resolved.address);
  };

  const handleSelectDestPrediction = async (pred: AutocompletePrediction) => {
    setDestFocused(false);
    const resolved = await resolvePredictionCoords(pred);
    if (!resolved) return;
    setDestPoint({
      lat: resolved.lat,
      lng: resolved.lng,
      label: resolved.address,
    });
    setDestText(resolved.address);
    recordRecentSearch.mutate({
      query_text: pred.main_text || pred.description,
      formatted_address: resolved.address,
      latitude: resolved.lat,
      longitude: resolved.lng,
      place_id: pred.place_id,
    });
  };

  const updatePickupFromCoords = async (lat: number, lng: number) => {
    const fallbackLabel = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
    setPickupPoint({ lat, lng, label: fallbackLabel });
    try {
      const rev = await reverseGeocode.mutateAsync({ lat, lng });
      const addr = rev.formatted_address || fallbackLabel;
      setPickupPoint({ lat, lng, label: addr });
      setPickupText(addr);
    } catch {
      setPickupText(fallbackLabel);
    }
  };

  const updateDestFromCoords = async (lat: number, lng: number) => {
    const fallbackLabel = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
    setDestPoint({ lat, lng, label: fallbackLabel });
    try {
      const rev = await reverseGeocode.mutateAsync({ lat, lng });
      const addr = rev.formatted_address || fallbackLabel;
      setDestPoint({ lat, lng, label: addr });
      setDestText(addr);
    } catch {
      setDestText(fallbackLabel);
    }
  };

  const handleDetectCurrentLocation = () => {
    if (typeof window === "undefined" || !navigator.geolocation) {
      toast.error(
        "Geolocation unavailable",
        "Your browser does not support GPS location."
      );
      return;
    }
    setDetectingGps(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        setDetectingGps(false);
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lng = Number(pos.coords.longitude.toFixed(6));
        setUserGpsLocation({ lat, lng, accuracy: pos.coords.accuracy });
        await updatePickupFromCoords(lat, lng);
        toast.success("Pickup updated to your GPS location");
      },
      (err) => {
        setDetectingGps(false);
        if (err.code === err.PERMISSION_DENIED) {
          toast.error(
            "Location permission denied",
            "Allow location access or tap 'Adjust on Map' to place your pickup pin."
          );
        } else {
          toast.error(
            "Unable to fetch GPS location",
            "Please search your pickup location or drag the map marker."
          );
        }
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleQuickCityJump = (slug: string) => {
    setSelectedCitySlug(slug);
    const preset = CITY_DEFAULT_PICKUPS[slug.toLowerCase()];
    if (preset) {
      setPickupPoint(preset);
      setPickupText(preset.label || "");
    } else {
      const center = getCityCenter(slug);
      const label = `${slug.charAt(0).toUpperCase() + slug.slice(1)} City Center`;
      setPickupPoint({ lat: center.lat, lng: center.lng, label });
      setPickupText(label);
    }
    setDestPoint(null);
    setDestText("");
    setEstimate(null);
  };

  const handleApplyPromo = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = promoInput.trim().toUpperCase();
    setAppliedPromo(cleaned || null);
  };

  const handleConfirmRide = async () => {
    if (!pickupPoint || !destPoint || !estimate?.is_serviceable) return;
    await createRideMutation.mutateAsync({
      pickup_latitude: pickupPoint.lat,
      pickup_longitude: pickupPoint.lng,
      pickup_address: pickupText || pickupPoint.label || "Pickup Location",
      destination_latitude: destPoint.lat,
      destination_longitude: destPoint.lng,
      destination_address: destText || destPoint.label || "Destination",
      promo_code: appliedPromo,
    });
  };

  const handleShareRide = async () => {
    if (!activeRide) return;
    const text = `Reisen Bike Ride (${activeRide.status})\nFrom: ${
      activeRide.pickup_address
    }\nTo: ${activeRide.destination_address}\nEstimated Fare: ${formatINR(
      activeRide.estimated_fare_paise
    )}`;

    if (typeof navigator !== "undefined" && navigator.share) {
      try {
        await navigator.share({ title: "My Reisen Bike Ride", text });
        return;
      } catch {
        // User cancelled or share unsupported; fall back to clipboard
      }
    }

    if (typeof navigator !== "undefined" && navigator.clipboard) {
      await navigator.clipboard.writeText(text);
      toast.success("Ride details copied to clipboard");
    }
  };

  const handleConfirmCancel = async () => {
    if (!activeRide) return;
    passengerCancelledRef.current = true;
    await cancelRideMutation.mutateAsync({
      rideOrRequestId: activeRide.id,
      reason: cancelReason.trim() || undefined,
    });
    lastActiveRef.current = null;
    setCancelModalOpen(false);
    setCancelReason("");
  };

  const handleSubmitRating = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!completedSummary) return;
    await rateRideMutation.mutateAsync({
      rideOrRequestId: completedSummary.ride_id || completedSummary.id,
      score: ratingScore,
      comment: ratingComment.trim() || undefined,
    });
    setCompletedSummary(null);
  };

  const savedLocations = savedLocationsQuery.data ?? [];
  const homePlace = savedLocations.find((l) => l.location_type === "home");
  const workPlace = savedLocations.find((l) => l.location_type === "work");
  const customPlaces = savedLocations.filter((l) => l.location_type === "other");
  const recentSearches = recentSearchesQuery.data ?? [];

  return (
    <div className="page-container py-6">
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Panel: Booking Controls or Active Ride Status */}
        <div className="space-y-5 lg:col-span-5">
          {/* Active Ride Status Card */}
          {activeRide ? (
            <Card className="border-2 border-brand-400 shadow-hover animate-slide-up">
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-100 text-brand-600">
                      <Bike className="h-4 w-4" />
                    </div>
                    <CardTitle className="text-lg">Active Ride</CardTitle>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={wsConnected ? "success" : "default"}>
                      <Radio className="h-3 w-3" />
                      {wsConnected ? "Live" : "Polling"}
                    </Badge>
                    <StatusBadge status={activeRide.status} />
                  </div>
                </div>
                {(activeRide.city_name || activeRide.pickup_zone_name) && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {activeRide.city_name && (
                      <Badge variant="brand">{activeRide.city_name}</Badge>
                    )}
                    {activeRide.pickup_zone_name && (
                      <Badge variant="default">
                        From: {activeRide.pickup_zone_name}
                      </Badge>
                    )}
                    {activeRide.destination_zone_name && (
                      <Badge variant="default">
                        To: {activeRide.destination_zone_name}
                      </Badge>
                    )}
                  </div>
                )}
              </CardHeader>

              <CardContent className="space-y-4">
                {/* 4-Stage Ride Timeline */}
                {(() => {
                  const stageMap: Record<string, number> = {
                    REQUESTED: 0,
                    SEARCHING_CAPTAIN: 0,
                    CAPTAIN_ASSIGNED: 1,
                    CAPTAIN_ARRIVING: 1,
                    CAPTAIN_ARRIVED: 2,
                    IN_PROGRESS: 3,
                    COMPLETED: 4,
                  };
                  const currentStage = stageMap[activeRide.status] ?? 0;
                  const stages = [
                    "Searching",
                    "Assigned",
                    "Arrived",
                    "In Progress",
                  ];
                  return (
                    <div className="grid grid-cols-4 gap-2">
                      {stages.map((label, idx) => (
                        <div key={label} className="space-y-1">
                          <div
                            className={cn(
                              "h-1.5 rounded-full transition-colors",
                              idx <= currentStage
                                ? "bg-brand-500"
                                : "bg-surface-border"
                            )}
                          />
                          <p
                            className={cn(
                              "text-[11px] font-medium",
                              idx <= currentStage
                                ? "text-text-primary"
                                : "text-text-muted"
                            )}
                          >
                            {label}
                          </p>
                        </div>
                      ))}
                    </div>
                  );
                })()}

                {/* Start-Ride PIN Box */}
                {activeRide.start_otp && (
                  <div className="flex items-center justify-between gap-3 rounded-xl border-2 border-brand-300 bg-brand-50 px-4 py-3">
                    <div className="flex items-center gap-2.5">
                      <KeyRound className="h-5 w-5 text-brand-600" />
                      <div>
                        <p className="text-xs font-bold uppercase tracking-wider text-brand-800">
                          Start-Ride PIN
                        </p>
                        <p className="text-[11px] text-brand-700">
                          Share this PIN with your Captain when boarding
                        </p>
                      </div>
                    </div>
                    <span className="rounded-lg bg-white px-3 py-1 font-mono text-xl font-extrabold tracking-widest text-brand-600 shadow-sm">
                      {activeRide.start_otp}
                    </span>
                  </div>
                )}

                {/* Assigned Captain & Vehicle Card */}
                {activeRide.captain && (
                  <div className="flex items-center justify-between gap-3 rounded-xl border border-surface-border bg-white p-3.5 shadow-card">
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-900 text-brand-400">
                        <User className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <p className="truncate text-sm font-bold text-text-primary">
                            {activeRide.captain.full_name || "Reisen Captain"}
                          </p>
                          {activeRide.captain.rating_average != null && (
                            <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-amber-600">
                              <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
                              {activeRide.captain.rating_average.toFixed(1)}
                            </span>
                          )}
                        </div>
                        <p className="truncate text-xs text-text-secondary">
                          {[
                            activeRide.captain.vehicle_make,
                            activeRide.captain.vehicle_model,
                            activeRide.captain.vehicle_color,
                          ]
                            .filter(Boolean)
                            .join(" ") || "Two-Wheeler"}
                          {activeRide.captain.vehicle_registration && (
                            <span className="ml-1.5 rounded bg-surface-tertiary px-1.5 py-0.5 font-mono font-bold text-text-primary">
                              {activeRide.captain.vehicle_registration}
                            </span>
                          )}
                        </p>
                      </div>
                    </div>
                    {activeRide.captain.mobile_number && (
                      <a
                        href={`tel:${activeRide.captain.mobile_number}`}
                        className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-green-50 text-status-success hover:bg-green-100"
                        title={`Call ${activeRide.captain.mobile_number}`}
                      >
                        <Phone className="h-4 w-4" />
                      </a>
                    )}
                  </div>
                )}

                <div className="space-y-2.5 rounded-xl bg-surface-secondary p-4 text-sm">
                  <div className="flex items-start gap-2.5">
                    <Navigation className="mt-0.5 h-4 w-4 shrink-0 text-status-success" />
                    <div>
                      <p className="text-[11px] font-semibold uppercase text-text-muted">
                        Pickup
                      </p>
                      <p className="font-medium text-text-primary">
                        {activeRide.pickup_address}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-start gap-2.5">
                    <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                    <div>
                      <p className="text-[11px] font-semibold uppercase text-text-muted">
                        Destination
                      </p>
                      <p className="font-medium text-text-primary">
                        {activeRide.destination_address}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-surface-border px-4 py-3 text-sm">
                  <span className="text-text-secondary">
                    {formatDistance(activeRide.estimated_distance_km)} •{" "}
                    {formatDuration(activeRide.estimated_duration_minutes)}
                  </span>
                  <span className="text-lg font-bold text-brand-600">
                    {formatINR(
                      activeRide.final_fare_paise ??
                        activeRide.estimated_fare_paise
                    )}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleShareRide}
                    leftIcon={<Share2 className="h-4 w-4" />}
                  >
                    Share Ride Details
                  </Button>
                  <Button
                    variant="destructive"
                    size="sm"
                    onClick={() => setSosModalOpen(true)}
                    leftIcon={<ShieldAlert className="h-4 w-4" />}
                  >
                    Emergency / SOS
                  </Button>
                </div>

                {activeRide.status !== "IN_PROGRESS" &&
                  activeRide.status !== "COMPLETED" && (
                    <Button
                      variant="outline"
                      className="w-full border-red-200 text-status-error hover:bg-red-50"
                      onClick={() => setCancelModalOpen(true)}
                      leftIcon={<XCircle className="h-4 w-4" />}
                    >
                      Cancel Ride Request
                    </Button>
                  )}
              </CardContent>
            </Card>
          ) : (
            <>
              {/* Location Selection Card */}
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="text-xl font-bold">
                      Book a Bike Ride
                    </CardTitle>
                    {activeCities.length > 0 && (
                      <select
                        value={selectedCitySlug}
                        onChange={(e) => handleQuickCityJump(e.target.value)}
                        aria-label="Select active city"
                        className="h-8 rounded-lg border border-surface-border bg-surface-secondary px-2.5 text-xs font-semibold text-text-primary focus-ring"
                      >
                        {activeCities.map((c) => (
                          <option key={c.id} value={c.slug}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                </CardHeader>

                <CardContent className="space-y-4">
                  {/* Pickup Input + Autocomplete */}
                  <div className="relative space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-semibold uppercase tracking-wider text-status-success">
                        Pickup Location
                      </label>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={handleDetectCurrentLocation}
                          disabled={detectingGps}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline disabled:opacity-50"
                        >
                          <Crosshair className="h-3 w-3" />
                          {detectingGps ? "Detecting..." : "Detect Current Location"}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setSelectMode(
                              selectMode === "pickup" ? null : "pickup"
                            )
                          }
                          className={cn(
                            "rounded px-1.5 py-0.5 text-[11px] font-semibold",
                            selectMode === "pickup"
                              ? "bg-brand-500 text-white"
                              : "bg-surface-tertiary text-text-secondary hover:text-text-primary"
                          )}
                        >
                          {selectMode === "pickup"
                            ? "Tap Map..."
                            : "Adjust on Map"}
                        </button>
                      </div>
                    </div>

                    <Input
                      placeholder="Search pickup landmark or street..."
                      value={pickupText}
                      onFocus={() => setPickupFocused(true)}
                      onBlur={() => setTimeout(() => setPickupFocused(false), 180)}
                      onChange={(e) => setPickupText(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key !== "Enter") return;
                        e.preventDefault();
                        setPickupFocused(false);
                        void resolveTypedAddress(
                          pickupText,
                          pickupAutocomplete.data?.predictions,
                          handleSelectPickupPrediction,
                          (pt) => {
                            setPickupPoint(pt);
                            setPickupText(pt.label || "");
                          }
                        );
                      }}
                      leftIcon={
                        <Navigation className="h-4 w-4 text-status-success" />
                      }
                    />

                    {pickupFocused &&
                      (pickupAutocomplete.data?.predictions?.length ?? 0) > 0 && (
                        <div className="absolute left-0 right-0 top-full z-20 mt-1 max-h-56 overflow-y-auto rounded-xl border border-surface-border bg-white shadow-hover">
                          {pickupAutocomplete.data!.predictions.map((pred) => (
                            <button
                              key={pred.place_id}
                              type="button"
                              onMouseDown={() =>
                                handleSelectPickupPrediction(pred)
                              }
                              className="flex w-full items-start gap-2.5 border-b border-surface-border/60 px-3.5 py-2.5 text-left last:border-0 hover:bg-surface-secondary"
                            >
                              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-status-success" />
                              <div className="min-w-0">
                                <p className="truncate text-sm font-medium text-text-primary">
                                  {pred.main_text || pred.description}
                                </p>
                                {pred.secondary_text && (
                                  <p className="truncate text-xs text-text-muted">
                                    {pred.secondary_text}
                                  </p>
                                )}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                  </div>

                  {/* Destination Input + Autocomplete */}
                  <div className="relative space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-semibold uppercase tracking-wider text-brand-600">
                        Where to?
                      </label>
                      <button
                        type="button"
                        onClick={() =>
                          setSelectMode(
                            selectMode === "dropoff" ? null : "dropoff"
                          )
                        }
                        className={cn(
                          "rounded px-1.5 py-0.5 text-[11px] font-semibold",
                          selectMode === "dropoff"
                            ? "bg-brand-500 text-white"
                            : "bg-surface-tertiary text-text-secondary hover:text-text-primary"
                        )}
                      >
                        {selectMode === "dropoff"
                          ? "Tap Map..."
                          : "Pick on Map"}
                      </button>
                    </div>

                    <Input
                      placeholder="Search destination, metro, tech park..."
                      value={destText}
                      onFocus={() => setDestFocused(true)}
                      onBlur={() => setTimeout(() => setDestFocused(false), 180)}
                      onChange={(e) => setDestText(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key !== "Enter") return;
                        e.preventDefault();
                        setDestFocused(false);
                        void resolveTypedAddress(
                          destText,
                          destAutocomplete.data?.predictions,
                          handleSelectDestPrediction,
                          (pt) => {
                            setDestPoint(pt);
                            setDestText(pt.label || "");
                          }
                        );
                      }}
                      leftIcon={<Search className="h-4 w-4 text-brand-500" />}
                      className="h-11 text-sm font-medium shadow-sm"
                    />

                    {destFocused &&
                      (destAutocomplete.data?.predictions?.length ?? 0) > 0 && (
                        <div className="absolute left-0 right-0 top-full z-20 mt-1 max-h-56 overflow-y-auto rounded-xl border border-surface-border bg-white shadow-hover">
                          {destAutocomplete.data!.predictions.map((pred) => (
                            <button
                              key={pred.place_id}
                              type="button"
                              onMouseDown={() =>
                                handleSelectDestPrediction(pred)
                              }
                              className="flex w-full items-start gap-2.5 border-b border-surface-border/60 px-3.5 py-2.5 text-left last:border-0 hover:bg-surface-secondary"
                            >
                              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                              <div className="min-w-0">
                                <p className="truncate text-sm font-medium text-text-primary">
                                  {pred.main_text || pred.description}
                                </p>
                                {pred.secondary_text && (
                                  <p className="truncate text-xs text-text-muted">
                                    {pred.secondary_text}
                                  </p>
                                )}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                  </div>

                  {/* Saved Places Bar */}
                  <div className="space-y-2 pt-1">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                        Saved Places
                      </p>
                      <Link
                        href="/profile#saved-places"
                        className="text-xs font-medium text-brand-600 hover:underline"
                      >
                        Manage
                      </Link>
                    </div>

                    <div className="grid grid-cols-2 gap-2.5">
                      {homePlace ? (
                        <button
                          type="button"
                          onClick={() => {
                            setDestPoint({
                              lat: homePlace.latitude,
                              lng: homePlace.longitude,
                              label: homePlace.address,
                            });
                            setDestText(homePlace.address);
                          }}
                          className="flex items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50/40"
                        >
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                            <Home className="h-4 w-4" />
                          </div>
                          <div className="min-w-0">
                            <p className="text-sm font-semibold text-text-primary">
                              Home
                            </p>
                            <p className="truncate text-xs text-text-muted">
                              {homePlace.address}
                            </p>
                          </div>
                        </button>
                      ) : (
                        <Link
                          href="/profile#saved-places"
                          className="flex items-center gap-2 rounded-xl border border-dashed border-surface-border p-3 text-xs font-semibold text-text-secondary hover:border-brand-300 hover:text-brand-600"
                        >
                          <Home className="h-4 w-4" />+ Set Home
                        </Link>
                      )}

                      {workPlace ? (
                        <button
                          type="button"
                          onClick={() => {
                            setDestPoint({
                              lat: workPlace.latitude,
                              lng: workPlace.longitude,
                              label: workPlace.address,
                            });
                            setDestText(workPlace.address);
                          }}
                          className="flex items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50/40"
                        >
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                            <Briefcase className="h-4 w-4" />
                          </div>
                          <div className="min-w-0">
                            <p className="text-sm font-semibold text-text-primary">
                              Work
                            </p>
                            <p className="truncate text-xs text-text-muted">
                              {workPlace.address}
                            </p>
                          </div>
                        </button>
                      ) : (
                        <Link
                          href="/profile#saved-places"
                          className="flex items-center gap-2 rounded-xl border border-dashed border-surface-border p-3 text-xs font-semibold text-text-secondary hover:border-brand-300 hover:text-brand-600"
                        >
                          <Briefcase className="h-4 w-4" />+ Set Work
                        </Link>
                      )}
                    </div>

                    {customPlaces.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {customPlaces.map((loc) => (
                          <button
                            key={loc.id}
                            type="button"
                            onClick={() => {
                              setDestPoint({
                                lat: loc.latitude,
                                lng: loc.longitude,
                                label: loc.address,
                              });
                              setDestText(loc.address);
                            }}
                            className="inline-flex items-center gap-1 rounded-full border border-surface-border bg-surface-secondary px-2.5 py-1 text-xs font-medium text-text-primary hover:border-brand-300"
                          >
                            <MapPin className="h-3 w-3 text-brand-500" />
                            {loc.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Recent Searches List */}
                  {recentSearches.length > 0 && (
                    <div className="space-y-2 pt-1">
                      <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                        Recent Searches
                      </p>
                      <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
                        {recentSearches.slice(0, 4).map((item) => (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => {
                              setDestPoint({
                                lat: item.latitude,
                                lng: item.longitude,
                                label: item.formatted_address,
                              });
                              setDestText(item.formatted_address);
                            }}
                            className="flex w-full items-start gap-3 p-3 text-left transition-colors hover:bg-surface-secondary"
                          >
                            <Clock className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
                            <div className="min-w-0">
                              <p className="truncate text-sm font-medium text-text-primary">
                                {item.query_text}
                              </p>
                              <p className="truncate text-xs text-text-secondary">
                                {item.formatted_address}
                              </p>
                            </div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Serviceability & Live Fare Estimate Card */}
              {pickupPoint && destPoint && (
                <Card
                  className={cn(
                    "animate-slide-up",
                    estimate && !estimate.is_serviceable
                      ? "border-amber-300 bg-amber-50/50"
                      : "border-brand-200 bg-brand-50/20"
                  )}
                >
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Bike className="h-5 w-5 text-brand-500" />
                        Reisen Bike Estimate
                      </CardTitle>
                      {estimate?.is_serviceable && (
                        <span className="text-xs font-medium text-text-secondary">
                          {formatDistance(estimate.estimated_distance_km)} •{" "}
                          {formatDuration(estimate.estimated_duration_minutes)}
                        </span>
                      )}
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-4">
                    {fareEstimateMutation.isPending && !estimate && !routeError ? (
                      <div className="py-4">
                        <LoadingSpinner
                          size="sm"
                          label="Calculating road route & fare estimate..."
                        />
                      </div>
                    ) : routeError ? (
                      <div className="space-y-3">
                        <div className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-white p-3.5 text-xs text-red-900">
                          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-status-error" />
                          <div className="space-y-1">
                            <p className="font-bold">
                              Route unavailable — fare cannot be estimated
                            </p>
                            <p className="text-red-800">{routeError}</p>
                          </div>
                        </div>
                        <Button size="lg" className="w-full" disabled>
                          Adjust Pickup or Destination to Continue
                        </Button>
                      </div>
                    ) : estimate && !estimate.is_serviceable ? (
                      <div className="space-y-3">
                        <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-white p-3.5 text-xs text-amber-950">
                          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                          <div className="space-y-1">
                            <p className="font-bold">
                              Route currently unserviceable (
                              <code className="font-mono">
                                {estimate.reason_code}
                              </code>
                              )
                            </p>
                            <p className="text-amber-900">
                              {estimate.validation_message}
                            </p>
                            {estimate.reason_code === "PICKUP_OUTSIDE_SERVICE_ZONE" && (
                              <div className="pt-1">
                                {(() => {
                                  const activeZone = (zonesQuery.data ?? []).find(
                                    (z) => z.is_active && z.allows_pickup
                                  );
                                  const ring = activeZone
                                    ? extractZoneRing(
                                        activeZone.coordinates,
                                        activeZone.geojson
                                      )
                                    : [];
                                  const centroid = getPolygonCentroid(ring);
                                  if (!activeZone || !centroid) return null;
                                  return (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        updatePickupFromCoords(
                                          Number(centroid[0].toFixed(6)),
                                          Number(centroid[1].toFixed(6))
                                        )
                                      }
                                      className="font-semibold text-brand-700 underline hover:text-brand-800"
                                    >
                                      Snap Pickup into {activeZone.name} Zone
                                    </button>
                                  );
                                })()}
                              </div>
                            )}
                          </div>
                        </div>
                        <Button size="lg" className="w-full" disabled>
                          Booking Unavailable Outside Service Area
                        </Button>
                      </div>
                    ) : estimate ? (
                      <>
                        {(estimate.city_name || estimate.pickup_zone_name) && (
                          <div className="flex flex-wrap gap-1.5">
                            {estimate.city_name && (
                              <Badge variant="brand">
                                {estimate.city_name}
                              </Badge>
                            )}
                            {estimate.pickup_zone_name && (
                              <Badge variant="success">
                                Pickup: {estimate.pickup_zone_name}
                              </Badge>
                            )}
                            {estimate.destination_zone_name && (
                              <Badge variant="info">
                                Drop-off: {estimate.destination_zone_name}
                              </Badge>
                            )}
                          </div>
                        )}

                        <FareDisplay
                          baseFarePaise={estimate.base_fare_paise}
                          distanceFarePaise={estimate.distance_fare_paise}
                          minimumFareAdjustmentPaise={
                            estimate.minimum_fare_adjustment_paise
                          }
                          discountPaise={estimate.promo_discount_paise}
                          totalFarePaise={estimate.estimated_fare_paise}
                          promoCode={estimate.promo_code}
                          farePolicyName={estimate.fare_configuration_name}
                          pricingScope={estimate.pricing_scope}
                          waitingChargePerMinPaise={
                            estimate.waiting_charge_per_min_paise
                          }
                          freeWaitingMinutes={estimate.free_waiting_minutes}
                          cancellationChargePaise={
                            estimate.cancellation_charge_paise
                          }
                        />

                        {/* Promo Code Bar */}
                        <form onSubmit={handleApplyPromo} className="space-y-1.5">
                          <div className="flex gap-2">
                            <Input
                              placeholder="Promo code (e.g. REISEN20)"
                              value={promoInput}
                              onChange={(e) => setPromoInput(e.target.value)}
                              leftIcon={<Tag className="h-3.5 w-3.5" />}
                              className="h-9 text-xs uppercase"
                            />
                            <Button
                              type="submit"
                              size="sm"
                              variant="secondary"
                              isLoading={fareEstimateMutation.isPending}
                            >
                              Apply
                            </Button>
                          </div>
                          {estimate.promo_error && (
                            <p className="text-xs text-status-error">
                              {estimate.promo_error}
                            </p>
                          )}
                        </form>

                        <Button
                          size="lg"
                          className="w-full"
                          onClick={handleConfirmRide}
                          isLoading={createRideMutation.isPending}
                        >
                          Confirm Bike Ride •{" "}
                          {formatINR(estimate.estimated_fare_paise)}
                        </Button>
                      </>
                    ) : null}
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>

        {/* Right Panel: Interactive OpenStreetMap / Leaflet Map */}
        <div className="lg:col-span-7">
          <PassengerRideMap
            cityNameOrSlug={selectedCity?.slug || selectedCitySlug}
            zones={zonesQuery.data ?? []}
            userLocation={userGpsLocation}
            nearbyCaptains={
              activeRide ? [] : nearbyCaptainsQuery.data?.captains ?? []
            }
            pickup={
              activeRide
                ? {
                    lat: activeRide.pickup_latitude,
                    lng: activeRide.pickup_longitude,
                    label: activeRide.pickup_address,
                  }
                : pickupPoint
            }
            destination={
              activeRide
                ? {
                    lat: activeRide.destination_latitude,
                    lng: activeRide.destination_longitude,
                    label: activeRide.destination_address,
                  }
                : destPoint
            }
            captainLocation={
              activeRide?.captain?.current_latitude != null &&
              activeRide?.captain?.current_longitude != null
                ? {
                    lat: activeRide.captain.current_latitude,
                    lng: activeRide.captain.current_longitude,
                    label: activeRide.captain.full_name || "Captain",
                    updatedAt: activeRide.captain.location_updated_at ?? null,
                    isStale: Boolean(activeRide.captain.is_location_stale),
                  }
                : null
            }
            routeCoordinates={
              activeRide?.route_coordinates ?? estimate?.route_coordinates ?? null
            }
            routeLoading={fareEstimateMutation.isPending}
            routeError={routeError}
            selectMode={activeRide ? null : selectMode}
            onMapSelect={async (lat, lng) => {
              if (selectMode === "pickup") {
                setSelectMode(null);
                await updatePickupFromCoords(lat, lng);
              } else if (selectMode === "dropoff") {
                setSelectMode(null);
                await updateDestFromCoords(lat, lng);
              }
            }}
            onPickupDragEnd={async (lat, lng) => {
              if (activeRide) return;
              await updatePickupFromCoords(lat, lng);
            }}
            onLocateMe={async (lat, lng, accuracy) => {
              setUserGpsLocation({ lat, lng, accuracy });
              if (activeRide) return;
              await updatePickupFromCoords(lat, lng);
            }}
          />
        </div>
      </div>

      {/* Cancel Confirmation Modal */}
      <Modal
        open={cancelModalOpen}
        onOpenChange={setCancelModalOpen}
        title="Cancel Ride Request"
        description="Are you sure you want to cancel your current ride request?"
      >
        <div className="space-y-4">
          <Input
            label="Reason (optional)"
            placeholder="Changed plans / Wait time too long"
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button
              variant="outline"
              onClick={() => setCancelModalOpen(false)}
            >
              Keep Waiting
            </Button>
            <Button
              variant="destructive"
              onClick={handleConfirmCancel}
              isLoading={cancelRideMutation.isPending}
            >
              Confirm Cancel
            </Button>
          </div>
        </div>
      </Modal>

      {/* SOS Safety Modal */}
      <SOSModal
        open={sosModalOpen}
        onOpenChange={setSosModalOpen}
        rideRequestId={activeRide?.id ?? null}
        latitude={activeRide?.pickup_latitude ?? pickupPoint?.lat ?? null}
        longitude={activeRide?.pickup_longitude ?? pickupPoint?.lng ?? null}
      />

      {/* Ride Completed & Rate Captain Modal */}
      <Modal
        open={!!completedSummary}
        onOpenChange={(open) => !open && setCompletedSummary(null)}
        title="Ride Completed!"
        description={
          completedSummary?.captain?.full_name
            ? `Hope you enjoyed your ride with ${completedSummary.captain.full_name}`
            : "Thank you for riding with Reisen"
        }
      >
        {completedSummary && (
          <form onSubmit={handleSubmitRating} className="space-y-4">
            <div className="flex items-center justify-between rounded-xl bg-surface-secondary p-4">
              <div>
                <p className="text-xs text-text-secondary">Final Cash Fare</p>
                <p className="text-2xl font-extrabold text-brand-600">
                  {formatINR(
                    completedSummary.final_fare_paise ??
                      completedSummary.estimated_fare_paise
                  )}
                </p>
              </div>
              <Link
                href="/ride/history"
                className="text-xs font-semibold text-brand-600 hover:underline"
              >
                View Receipt →
              </Link>
            </div>

            <div className="space-y-2 text-center">
              <p className="text-sm font-medium text-text-primary">
                Rate your Captain
              </p>
              <div className="flex items-center justify-center gap-2">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    type="button"
                    onClick={() => setRatingScore(star)}
                    aria-label={`Rate ${star} stars`}
                    className="rounded-lg p-1.5 transition-transform hover:scale-110"
                  >
                    <Star
                      className={cn(
                        "h-7 w-7",
                        star <= ratingScore
                          ? "fill-amber-400 text-amber-500"
                          : "text-slate-300"
                      )}
                    />
                  </button>
                ))}
              </div>
            </div>

            <Input
              label="Feedback (optional)"
              placeholder="Safe driving, punctual pickup..."
              value={ratingComment}
              onChange={(e) => setRatingComment(e.target.value)}
            />

            <div className="flex justify-end gap-3">
              <Button
                type="button"
                variant="outline"
                onClick={() => setCompletedSummary(null)}
              >
                Skip
              </Button>
              <Button type="submit" isLoading={rateRideMutation.isPending}>
                Submit Rating
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
