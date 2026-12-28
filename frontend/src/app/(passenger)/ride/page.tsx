"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpDown,
  Bike,
  Briefcase,
  ChevronDown,
  ChevronUp,
  Clock,
  Home,
  KeyRound,
  Loader2,
  MapPin,
  Navigation,
  Phone,
  Radio,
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
import { VehicleIllustration } from "@/components/shared/VehicleIllustration";
import { VehicleSelector } from "@/components/ride/VehicleSelector";
import { VerifyMobileOTPForm } from "@/components/auth/VerifyMobileOTPForm";
import { useCurrentUser } from "@/hooks/useAuth";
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
  useMultiCategoryEstimates,
  useRateRide,
} from "@/hooks/useRides";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { apiClient } from "@/lib/api-client";
import {
  formatAccuracyLabel,
  getAccurateCurrentPosition,
  haversineMeters,
} from "@/lib/geolocation";
import {
  LocationSearchInput,
  sortAndFilterNearbyPredictions,
} from "@/components/ride/LocationSearchInput";
import {
  ActiveRideRequest,
  AutocompletePrediction,
  MultiCategoryRideEstimatesResponse,
  RideCategoryEstimateItem,
  RideEstimate,
} from "@/types";
import { cn, formatDistance, formatDuration, formatINR } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

function useDebouncedValue<T>(value: T, delayMs = 220): T {
  const [debounced, setDebounced] = React.useState(value);
  React.useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return debounced;
}

const CITY_DEFAULT_PICKUPS: Record<string, LatLngPoint> = {
  delhi: {
    lat: 28.6315,
    lng: 77.2167,
    label: "Connaught Place, New Delhi, Delhi",
  },
  mumbai: {
    lat: 19.0596,
    lng: 72.8295,
    label: "Bandra West, Mumbai, Maharashtra",
  },
  hyderabad: {
    lat: 17.4483,
    lng: 78.3812,
    label: "HITEC City Cyber Towers, Hyderabad, Telangana",
  },
  pune: {
    lat: 18.5314,
    lng: 73.8446,
    label: "Shivajinagar, Pune, Maharashtra",
  },
  jaipur: {
    lat: 26.9154,
    lng: 75.8189,
    label: "MI Road, Jaipur, Rajasthan",
  },
  lucknow: {
    lat: 26.8506,
    lng: 80.9499,
    label: "Hazratganj, Lucknow, Uttar Pradesh",
  },
  indore: {
    lat: 22.7533,
    lng: 75.8937,
    label: "Vijay Nagar Square, Indore, Madhya Pradesh",
  },
  bhopal: {
    lat: 23.2332,
    lng: 77.4344,
    label: "MP Nagar Zone 1, Bhopal, Madhya Pradesh",
  },
  chandigarh: {
    lat: 30.7398,
    lng: 76.7827,
    label: "Sector 17 Plaza, Chandigarh",
  },
  ahmedabad: {
    lat: 23.0225,
    lng: 72.5714,
    label: "Navrangpura, Ahmedabad, Gujarat",
  },
  surat: {
    lat: 21.1702,
    lng: 72.8311,
    label: "Adajan, Surat, Gujarat",
  },
  bengaluru: {
    lat: 12.9784,
    lng: 77.6408,
    label: "Indiranagar 100 Ft Road, Bengaluru, Karnataka",
  },
};

function getFriendlyCoverageMessage(
  estimate: RideEstimate,
  activeCityNames: string
): { title: string; subtitle: string } {
  switch (estimate.reason_code) {
    case "PICKUP_OUTSIDE_SERVICE_ZONE":
    case "DROPOFF_OUTSIDE_SERVICE_ZONE":
      return {
        title: "Location outside active service cities",
        subtitle: activeCityNames
          ? `Currently serving ${activeCityNames}. Select an operating city above or place both pins inside the shaded service zone.`
          : "No operating cities are active yet. Ask an Admin to launch a city first.",
      };
    case "CROSS_CITY_NOT_SUPPORTED":
      return {
        title: "Inter-city rides aren't supported yet",
        subtitle: estimate.city_name
          ? `Please keep both pickup and drop-off inside ${estimate.city_name}.`
          : estimate.validation_message,
      };
    case "LOCATIONS_TOO_CLOSE":
      return {
        title: "Pickup and drop-off are too close",
        subtitle: "Pick a destination at least 50 meters away.",
      };
    case "ROUTE_UNAVAILABLE":
      return {
        title: "No bike route found",
        subtitle: estimate.validation_message,
      };
    default:
      return {
        title: "Route not currently serviceable",
        subtitle: estimate.validation_message,
      };
  }
}

export default function PassengerRidePage() {
  const meQuery = useCurrentUser();
  const [mobilePromptOpen, setMobilePromptOpen] = React.useState(false);

  // Active cities & zones for coverage context
  const citiesQuery = useActiveCities();
  const activeCities = React.useMemo(
    () => citiesQuery.data ?? [],
    [citiesQuery.data]
  );
  const [selectedCitySlug, setSelectedCitySlug] = React.useState("");
  const [selectedZoneId, setSelectedZoneId] = React.useState<string>("");
  const selectedCity = activeCities.find(
    (c) =>
      c.slug === selectedCitySlug ||
      c.name.toLowerCase() === selectedCitySlug.toLowerCase()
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

  // Booking location state (initialized cleanly via GPS or first active operating city)
  const [pickupPoint, setPickupPoint] = React.useState<LatLngPoint | null>(null);
  const [pickupText, setPickupText] = React.useState("");
  const [pickupFocused, setPickupFocused] = React.useState(false);

  const [destPoint, setDestPoint] = React.useState<LatLngPoint | null>(null);
  const [destText, setDestText] = React.useState("");
  const [destFocused, setDestFocused] = React.useState(false);

  const [selectMode, setSelectMode] = React.useState<"pickup" | "dropoff" | null>(
    null
  );
  const [detectingGps, setDetectingGps] = React.useState(false);
  const [showFareDetails, setShowFareDetails] = React.useState(false);
  const [searchingElapsedSec, setSearchingElapsedSec] = React.useState(0);
  const [userGpsLocation, setUserGpsLocation] = React.useState<{
    lat: number;
    lng: number;
    accuracy?: number;
  } | null>(null);
  const hasAutoInitPickupRef = React.useRef(false);

  // Promo, multi-vehicle category & estimate state
  const [selectedCategorySlug, setSelectedCategorySlug] =
    React.useState<string>("bike");
  const [promoInput, setPromoInput] = React.useState("");
  const [appliedPromo, setAppliedPromo] = React.useState<string | null>(null);
  const [multiEstimate, setMultiEstimate] =
    React.useState<MultiCategoryRideEstimatesResponse | null>(null);
  const [estimate, setEstimate] = React.useState<RideEstimate | null>(null);
  const [routeError, setRouteError] = React.useState<string | null>(null);

  const nearbyCaptainsQuery = useNearbyCaptains(
    pickupPoint?.lat,
    pickupPoint?.lng,
    !activeRide && Boolean(pickupPoint),
    selectedCategorySlug
  );

  // Cancel, SOS & Rating modals
  const [cancelModalOpen, setCancelModalOpen] = React.useState(false);
  const [cancelReason, setCancelReason] = React.useState("");
  const [sosModalOpen, setSosModalOpen] = React.useState(false);
  const [completedSummary, setCompletedSummary] =
    React.useState<ActiveRideRequest | null>(null);
  const [ratingScore, setRatingScore] = React.useState(5);
  const [ratingComment, setRatingComment] = React.useState("");

  const multiEstimateMutation = useMultiCategoryEstimates();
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

  // Auto-init accurate GPS location & reverse-geocode if location permission is already granted
  React.useEffect(() => {
    if (typeof window === "undefined" || !navigator.geolocation) return;
    if (!navigator.permissions?.query) return;
    let cancelled = false;
    navigator.permissions
      .query({ name: "geolocation" })
      .then(async (perm) => {
        if (cancelled || perm.state !== "granted") return;
        try {
          const reading = await getAccurateCurrentPosition({
            desiredAccuracyMeters: 35,
            maxWaitMs: 5000,
          });
          if (cancelled) return;
          setUserGpsLocation(reading);
          if (!hasAutoInitPickupRef.current) {
            hasAutoInitPickupRef.current = true;
            await updatePickupFromCoords(reading.lat, reading.lng);
          }
        } catch {
          // Ignore silent GPS fallback failure on auto-init
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Live elapsed timer while searching for a captain
  React.useEffect(() => {
    if (
      !activeRide ||
      (activeRide.status !== "SEARCHING_CAPTAIN" &&
        activeRide.status !== "REQUESTED")
    ) {
      setSearchingElapsedSec(0);
      return;
    }
    const startMs = Date.parse(activeRide.created_at) || Date.now();
    const sync = () =>
      setSearchingElapsedSec(Math.max(0, Math.floor((Date.now() - startMs) / 1000)));
    sync();
    const id = setInterval(sync, 1000);
    return () => clearInterval(id);
  }, [activeRide]);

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

  // Active city zones as instant local suggestions + area filter chips
  const zoneQuickSuggestions = React.useMemo<AutocompletePrediction[]>(() => {
    const activeCityLabel = selectedCity?.name || "Active City";
    const items: AutocompletePrediction[] = [];
    for (const z of zonesQuery.data ?? []) {
      if (!z.is_active || z.zone_type === "restricted") continue;
      const ring = extractZoneRing(z.coordinates, z.geojson);
      const cent = getPolygonCentroid(ring);
      if (!cent) continue;
      items.push({
        place_id: `zone-${z.id}`,
        description: `${z.name}, ${activeCityLabel}`,
        main_text: z.name,
        secondary_text: `Service Area • ${activeCityLabel}`,
        latitude: cent[0],
        longitude: cent[1],
        result_type: "service_zone",
      });
    }
    return items;
  }, [zonesQuery.data, selectedCity?.name]);

  const selectedAreaZone = React.useMemo(() => {
    if (!selectedZoneId) return null;
    return zoneQuickSuggestions.find((z) => z.place_id === `zone-${selectedZoneId}`) || null;
  }, [selectedZoneId, zoneQuickSuggestions]);

  const searchBias = React.useMemo(() => {
    const cityId = selectedCity?.id ?? null;
    const cityName = selectedCity?.name ?? null;
    const zoneId = selectedZoneId || null;

    if (selectedAreaZone?.latitude != null && selectedAreaZone?.longitude != null) {
      return {
        lat: selectedAreaZone.latitude,
        lng: selectedAreaZone.longitude,
        cityId,
        cityName,
        zoneId,
        radiusKm: 40,
      };
    }
    if (pickupPoint) {
      return {
        lat: pickupPoint.lat,
        lng: pickupPoint.lng,
        cityId,
        cityName,
        zoneId,
        radiusKm: 45,
      };
    }
    const firstZone = zoneQuickSuggestions[0];
    if (firstZone?.latitude != null && firstZone?.longitude != null) {
      return {
        lat: firstZone.latitude,
        lng: firstZone.longitude,
        cityId,
        cityName,
        zoneId,
        radiusKm: 45,
      };
    }
    if (selectedCity) {
      const center = getCityCenter(selectedCity.slug || selectedCity.name);
      return {
        lat: center.lat,
        lng: center.lng,
        cityId,
        cityName,
        zoneId,
        radiusKm: 45,
      };
    }
    return undefined;
  }, [selectedAreaZone, pickupPoint, zoneQuickSuggestions, selectedCity, selectedZoneId]);

  const biasOrigin = React.useMemo(
    () =>
      searchBias?.lat != null && searchBias?.lng != null
        ? { lat: searchBias.lat, lng: searchBias.lng }
        : userGpsLocation
          ? { lat: userGpsLocation.lat, lng: userGpsLocation.lng }
          : null,
    [searchBias, userGpsLocation]
  );

  // Responsive debounced autocomplete queries (triggers fast on 2+ characters)
  const debouncedPickup = useDebouncedValue(pickupText, 160);
  const debouncedDest = useDebouncedValue(destText, 160);

  const pickupAutocomplete = usePlacesAutocomplete(
    pickupFocused ? debouncedPickup : "",
    searchBias
  );
  const destAutocomplete = usePlacesAutocomplete(
    destFocused ? debouncedDest : "",
    searchBias
  );

  const savedLocationsList = React.useMemo(
    () => savedLocationsQuery.data ?? [],
    [savedLocationsQuery.data]
  );
  const recentSearchesList = React.useMemo(
    () => recentSearchesQuery.data ?? [],
    [recentSearchesQuery.data]
  );

  const buildCombinedSuggestions = React.useCallback(
    (
      rawText: string,
      apiPredictions?: AutocompletePrediction[]
    ): AutocompletePrediction[] => {
      const q = rawText.trim().toLowerCase();
      const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
      const matchesQuery = (...fields: (string | null | undefined)[]) => {
        if (tokens.length === 0) return true;
        const combined = fields.filter(Boolean).join(" ").toLowerCase();
        return tokens.every((tok) => combined.includes(tok));
      };

      const local: AutocompletePrediction[] = [];
      for (const s of savedLocationsList) {
        if (matchesQuery(s.label, s.address)) {
          local.push({
            place_id: `saved-${s.id}`,
            description: s.address,
            main_text: `${s.label} (${s.location_type === "home" ? "Home" : s.location_type === "work" ? "Work" : "Saved"})`,
            secondary_text: s.address,
            latitude: s.latitude,
            longitude: s.longitude,
            result_type: "saved",
          });
        }
      }
      for (const r of recentSearchesList) {
        if (matchesQuery(r.query_text, r.formatted_address)) {
          local.push({
            place_id: `recent-${r.id}`,
            description: r.formatted_address,
            main_text: r.query_text,
            secondary_text: r.formatted_address,
            latitude: r.latitude,
            longitude: r.longitude,
            result_type: "recent",
          });
        }
      }
      for (const z of zoneQuickSuggestions) {
        if (matchesQuery(z.main_text, z.description)) {
          local.push(z);
        }
      }

      const merged: AutocompletePrediction[] = [];
      const seenKeys = new Set<string>();
      const pushUnique = (item: AutocompletePrediction) => {
        const key = (item.main_text || item.description).trim().toLowerCase();
        if (!key || seenKeys.has(key)) return;
        seenKeys.add(key);
        merged.push(item);
      };

      if (q.length < 2) {
        local.forEach(pushUnique);
        return sortAndFilterNearbyPredictions(merged, q, biasOrigin, 80).slice(0, 10);
      }

      local
        .filter((i) => i.result_type === "saved" || i.result_type === "recent")
        .slice(0, 3)
        .forEach(pushUnique);
      (apiPredictions ?? []).forEach(pushUnique);
      local
        .filter((i) => i.result_type === "service_zone")
        .slice(0, 4)
        .forEach(pushUnique);

      return sortAndFilterNearbyPredictions(merged, q, biasOrigin, 80).slice(0, 12);
    },
    [savedLocationsList, recentSearchesList, zoneQuickSuggestions, biasOrigin]
  );

  const pickupSuggestions = React.useMemo(
    () => buildCombinedSuggestions(pickupText, pickupAutocomplete.data?.predictions),
    [buildCombinedSuggestions, pickupText, pickupAutocomplete.data?.predictions]
  );
  const destSuggestions = React.useMemo(
    () => buildCombinedSuggestions(destText, destAutocomplete.data?.predictions),
    [buildCombinedSuggestions, destText, destAutocomplete.data?.predictions]
  );

  // Default city & pickup initialization once active cities (or zones) load
  React.useEffect(() => {
    if (activeCities.length === 0) return;
    if (!selectedCity) {
      setSelectedCitySlug(activeCities[0].slug);
    }
  }, [activeCities, selectedCity]);

  React.useEffect(() => {
    if (hasAutoInitPickupRef.current || pickupPoint || activeRide || !selectedCity) {
      return;
    }
    hasAutoInitPickupRef.current = true;
    const preset =
      CITY_DEFAULT_PICKUPS[selectedCity.slug.toLowerCase()] ||
      CITY_DEFAULT_PICKUPS[selectedCity.name.toLowerCase()];
    if (preset) {
      setPickupPoint(preset);
      setPickupText(preset.label || "");
      return;
    }
    const activeZone = (zonesQuery.data ?? []).find(
      (z) => z.is_active && z.allows_pickup
    );
    const ring = activeZone
      ? extractZoneRing(activeZone.coordinates, activeZone.geojson)
      : [];
    const centroid = getPolygonCentroid(ring);
    if (centroid) {
      const label = `${selectedCity.name} (${activeZone?.name || "Center"})`;
      setPickupPoint({ lat: centroid[0], lng: centroid[1], label });
      setPickupText(label);
      return;
    }
    const center = getCityCenter(selectedCity.slug || selectedCity.name);
    const label = `${selectedCity.name} City Center`;
    setPickupPoint({ lat: center.lat, lng: center.lng, label });
    setPickupText(label);
  }, [selectedCity, zonesQuery.data, pickupPoint, activeRide]);

  const buildEstimateFromCategory = React.useCallback(
    (
      multi: MultiCategoryRideEstimatesResponse,
      cat?: RideCategoryEstimateItem | null
    ): RideEstimate => {
      if (!multi.is_serviceable) {
        return {
          is_serviceable: false,
          route_available: multi.route_available,
          reason_code: multi.reason_code,
          validation_message: multi.validation_message,
          city_id: multi.city_id,
          city_name: multi.city_name,
          pickup_zone_id: multi.pickup_zone_id,
          pickup_zone_name: multi.pickup_zone_name,
          destination_zone_id: multi.destination_zone_id,
          destination_zone_name: multi.destination_zone_name,
          estimated_distance_km: 0,
          estimated_duration_minutes: 0,
          currency: multi.currency,
          base_fare_paise: 0,
          distance_fare_paise: 0,
          minimum_fare_paise: 0,
          minimum_fare_adjustment_paise: 0,
          waiting_charge_per_min_paise: 0,
          free_waiting_minutes: 0,
          cancellation_charge_paise: 0,
          promo_discount_paise: 0,
          estimated_fare_paise: 0,
        };
      }
      const chosen =
        cat ??
        multi.categories.find((c) => c.is_bookable && !c.is_coming_soon) ??
        multi.categories[0];
      return {
        is_serviceable: Boolean(chosen ? chosen.is_bookable : true),
        route_available: multi.route_available,
        fare_type: chosen?.is_bookable ? "estimated" : "unavailable",
        reason_code:
          chosen && !chosen.is_bookable
            ? chosen.availability_reason_code.toUpperCase()
            : multi.reason_code,
        validation_message:
          chosen && !chosen.is_bookable
            ? chosen.availability_message
            : multi.validation_message,
        city_id: multi.city_id,
        city_name: multi.city_name,
        pickup_zone_id: multi.pickup_zone_id,
        pickup_zone_name: multi.pickup_zone_name,
        destination_zone_id: multi.destination_zone_id,
        destination_zone_name: multi.destination_zone_name,
        vehicle_category_id: chosen?.vehicle_category_id,
        vehicle_category_slug: chosen?.vehicle_category_slug || "bike",
        vehicle_category_name: chosen?.display_name || "Bike",
        is_bookable: chosen?.is_bookable ?? true,
        area_available: chosen?.area_available ?? true,
        estimated_arrival_minutes: chosen?.estimated_arrival_minutes ?? null,
        available_captains_count: chosen?.available_captains_count ?? 0,
        estimated_distance_km:
          chosen?.estimated_distance_km ?? multi.estimated_distance_km,
        estimated_duration_minutes:
          chosen?.estimated_duration_minutes ?? multi.estimated_duration_minutes,
        distance_meters: multi.distance_meters,
        duration_seconds: multi.duration_seconds,
        route_polyline: multi.route_polyline,
        route_coordinates: multi.route_coordinates,
        distance_source: multi.distance_source,
        currency: multi.currency,
        fare_configuration_id: chosen?.fare_configuration_id,
        fare_configuration_name: chosen?.fare_configuration_name,
        pricing_scope: chosen?.pricing_scope,
        fare_config_version: chosen?.fare_config_version ?? 1,
        base_fare_paise: chosen?.base_fare_paise ?? 0,
        distance_fare_paise: chosen?.distance_fare_paise ?? 0,
        per_minute_fare_paise: chosen?.per_minute_fare_paise ?? 0,
        time_fare_paise: chosen?.time_fare_paise ?? 0,
        booking_fee_paise: chosen?.booking_fee_paise ?? 0,
        minimum_fare_paise: chosen?.minimum_fare_paise ?? 0,
        minimum_fare_adjustment_paise:
          chosen?.minimum_fare_adjustment_paise ?? 0,
        min_distance_km: chosen?.min_distance_km ?? 0,
        waiting_charge_per_min_paise: chosen?.waiting_charge_per_min_paise ?? 0,
        free_waiting_minutes: chosen?.free_waiting_minutes ?? 3,
        cancellation_charge_paise: chosen?.cancellation_charge_paise ?? 0,
        rounding_unit_paise: chosen?.rounding_unit_paise ?? 1,
        surge_multiplier: chosen?.surge_multiplier ?? 1,
        promo_code: chosen?.promo_code ?? null,
        promo_discount_paise: chosen?.promo_discount_paise ?? 0,
        promo_error: chosen?.promo_error ?? null,
        estimated_fare_paise: chosen?.estimated_fare_paise ?? 0,
      };
    },
    []
  );

  const selectedCategoryItem = React.useMemo(() => {
    const list = multiEstimate?.categories ?? [];
    if (!list.length) return null;
    return (
      list.find((c) => c.vehicle_category_slug === selectedCategorySlug) ??
      list.find((c) => c.is_bookable && !c.is_coming_soon) ??
      list[0]
    );
  }, [multiEstimate, selectedCategorySlug]);

  // Automatically recalculate road-based multi-vehicle estimates when pickup, destination, or promo changes
  const selectedCategorySlugRef = React.useRef(selectedCategorySlug);
  selectedCategorySlugRef.current = selectedCategorySlug;

  const { mutateAsync: runMultiEstimate } = multiEstimateMutation;
  React.useEffect(() => {
    if (!pickupPoint || !destPoint || activeRide) {
      if (!destPoint) {
        setMultiEstimate(null);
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
      setMultiEstimate(null);
      setEstimate(null);
      setRouteError(
        "Pickup and destination locations must be at least 50 meters apart."
      );
      return;
    }

    let cancelled = false;
    setRouteError(null);
    runMultiEstimate({
      pickup_latitude: pickupPoint.lat,
      pickup_longitude: pickupPoint.lng,
      destination_latitude: destPoint.lat,
      destination_longitude: destPoint.lng,
      promo_code: appliedPromo,
    })
      .then((res) => {
        if (cancelled) return;
        setMultiEstimate(res);
        if (!res.is_serviceable && res.reason_code === "ROUTE_UNAVAILABLE") {
          setRouteError(res.validation_message);
          setEstimate(null);
          return;
        }
        const preferred =
          res.categories.find(
            (c) =>
              c.vehicle_category_slug === selectedCategorySlugRef.current &&
              c.is_bookable &&
              !c.is_coming_soon
          ) ??
          res.categories.find((c) => c.is_bookable && !c.is_coming_soon) ??
          res.categories[0];
        if (preferred) {
          setSelectedCategorySlug(preferred.vehicle_category_slug);
        }
        setEstimate(buildEstimateFromCategory(res, preferred));
      })
      .catch((err) => {
        if (!cancelled) {
          setMultiEstimate(null);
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
  }, [
    pickupPoint,
    destPoint,
    appliedPromo,
    activeRide,
    runMultiEstimate,
    buildEstimateFromCategory,
  ]);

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
    const areaContext = selectedAreaZone?.main_text || selectedCity?.name || "";
    const scopedQuery =
      areaContext && !query.toLowerCase().includes(areaContext.toLowerCase())
        ? `${query}, ${areaContext}`
        : query;
    try {
      const geo = await geocodeAddress.mutateAsync(scopedQuery);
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

  const handleDetectCurrentLocation = async () => {
    setDetectingGps(true);
    try {
      const reading = await getAccurateCurrentPosition({
        desiredAccuracyMeters: 35,
        maxWaitMs: 6000,
      });
      setUserGpsLocation(reading);
      await updatePickupFromCoords(reading.lat, reading.lng);
      const accHint = formatAccuracyLabel(reading.accuracy);
      toast.success(
        "Pickup locked to your current GPS location",
        accHint || undefined
      );
    } catch (err) {
      toast.error(
        "Unable to fetch exact GPS location",
        err instanceof Error
          ? err.message
          : "Please search your pickup location or drag the map marker."
      );
    } finally {
      setDetectingGps(false);
    }
  };

  const handleSelectAreaZone = (zonePred: AutocompletePrediction | null) => {
    if (!zonePred) {
      setSelectedZoneId("");
      return;
    }
    const zoneUuid = zonePred.place_id.replace(/^zone-/, "");
    setSelectedZoneId(zoneUuid);
    hasAutoInitPickupRef.current = true;
    if (zonePred.latitude != null && zonePred.longitude != null) {
      setPickupPoint({
        lat: zonePred.latitude,
        lng: zonePred.longitude,
        label: zonePred.description,
      });
      setPickupText(zonePred.description);
    }
    setDestPoint(null);
    setDestText("");
    setMultiEstimate(null);
    setEstimate(null);
    setRouteError(null);
  };

  const handleQuickCityJump = (slug: string) => {
    setSelectedCitySlug(slug);
    setSelectedZoneId("");
    hasAutoInitPickupRef.current = true;
    const targetCity = activeCities.find(
      (c) => c.slug === slug || c.name.toLowerCase() === slug.toLowerCase()
    );
    const preset =
      CITY_DEFAULT_PICKUPS[slug.toLowerCase()] ||
      (targetCity ? CITY_DEFAULT_PICKUPS[targetCity.name.toLowerCase()] : undefined);
    if (preset) {
      setPickupPoint(preset);
      setPickupText(preset.label || "");
    } else {
      const center = getCityCenter(targetCity?.slug || targetCity?.name || slug);
      const cityLabel =
        targetCity?.name || slug.charAt(0).toUpperCase() + slug.slice(1);
      const label = `${cityLabel} City Center`;
      setPickupPoint({ lat: center.lat, lng: center.lng, label });
      setPickupText(label);
    }
    setDestPoint(null);
    setDestText("");
    setMultiEstimate(null);
    setEstimate(null);
    setRouteError(null);
  };

  const handleSwapPickupAndDest = () => {
    if (!pickupPoint && !destPoint) return;
    const prevPickup = pickupPoint;
    const prevPickupText = pickupText;
    const prevDest = destPoint;
    const prevDestText = destText;
    setPickupPoint(prevDest);
    setPickupText(prevDestText);
    setDestPoint(prevPickup);
    setDestText(prevPickupText);
  };

  const handleApplyPromo = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = promoInput.trim().toUpperCase();
    setAppliedPromo(cleaned || null);
  };

  const handleSelectVehicleCategory = (catItem: RideCategoryEstimateItem) => {
    if (!catItem.is_bookable || catItem.is_coming_soon) return;
    setSelectedCategorySlug(catItem.vehicle_category_slug);
    if (multiEstimate) {
      setEstimate(buildEstimateFromCategory(multiEstimate, catItem));
    }
  };

  const submitRideBooking = async () => {
    if (
      !pickupPoint ||
      !destPoint ||
      !estimate?.is_serviceable ||
      estimate.is_bookable === false
    )
      return;
    await createRideMutation.mutateAsync({
      pickup_latitude: pickupPoint.lat,
      pickup_longitude: pickupPoint.lng,
      pickup_address: pickupText || pickupPoint.label || "Pickup Location",
      destination_latitude: destPoint.lat,
      destination_longitude: destPoint.lng,
      destination_address: destText || destPoint.label || "Destination",
      promo_code: appliedPromo,
      vehicle_category_id:
        selectedCategoryItem?.vehicle_category_id ??
        estimate.vehicle_category_id ??
        null,
      vehicle_category:
        selectedCategoryItem?.vehicle_category_slug ??
        estimate.vehicle_category_slug ??
        "bike",
    });
  };

  const handleConfirmRide = async () => {
    if (
      !pickupPoint ||
      !destPoint ||
      !estimate?.is_serviceable ||
      estimate.is_bookable === false
    )
      return;
    if (meQuery.data && !meQuery.data.mobile_number) {
      setMobilePromptOpen(true);
      return;
    }
    await submitRideBooking();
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

  const activeCityNames = React.useMemo(
    () => activeCities.map((c) => c.name).join(", "),
    [activeCities]
  );

  return (
    <div className="page-container py-3 sm:py-6">
      <div className="grid grid-cols-1 gap-3 sm:gap-5 lg:grid-cols-12">
        {/* Booking Controls or Active Ride Status (below map on mobile, left on desktop) */}
        <div className="order-2 min-w-0 space-y-4 lg:order-1 lg:col-span-5">
          {/* Active Ride Status Card */}
          {activeRide ? (
            <Card className="min-w-0 border-2 border-brand-400 shadow-hover animate-slide-up">
              <CardHeader className="p-4 pb-3 sm:p-6 sm:pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <div className="flex h-9 w-11 items-center justify-center rounded-lg bg-brand-50">
                      <VehicleIllustration
                        iconKey={activeRide.vehicle_category_slug || "bike"}
                        className="h-7 w-9"
                      />
                    </div>
                    <div>
                      <CardTitle className="text-base sm:text-lg">
                        Active {activeRide.vehicle_category_name || "Bike"} Ride
                      </CardTitle>
                    </div>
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

              <CardContent className="space-y-4 p-4 pt-0 sm:p-6 sm:pt-0">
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

                {/* Live Captain Search Radar Banner */}
                {(activeRide.status === "SEARCHING_CAPTAIN" ||
                  activeRide.status === "REQUESTED") && (
                  <div className="flex items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50/70 px-4 py-3 text-xs text-brand-950">
                    <div className="flex items-center gap-2.5">
                      <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
                      <div>
                        <p className="font-semibold">
                          Finding nearest available captain
                          {activeRide.city_name ? ` in ${activeRide.city_name}` : ""}...
                        </p>
                        <p className="text-[11px] text-brand-800">
                          Waiting for a nearby{" "}
                          {activeRide.vehicle_category_name || "Bike"} captain to
                          accept.
                        </p>
                      </div>
                    </div>
                    <span className="font-mono text-xs font-bold text-brand-700">
                      {Math.floor(searchingElapsedSec / 60)}:
                      {String(searchingElapsedSec % 60).padStart(2, "0")}
                    </span>
                  </div>
                )}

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
                            .join(" ") ||
                            activeRide.captain.vehicle_category_name ||
                            activeRide.vehicle_category_name ||
                            "Vehicle"}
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
                  <div className="flex min-w-0 items-start gap-2.5">
                    <Navigation className="mt-0.5 h-4 w-4 shrink-0 text-status-success" />
                    <div className="min-w-0 flex-1">
                      <p className="text-[11px] font-semibold uppercase text-text-muted">
                        Pickup
                      </p>
                      <p className="break-words font-medium text-text-primary">
                        {activeRide.pickup_address}
                      </p>
                    </div>
                  </div>
                  <div className="flex min-w-0 items-start gap-2.5">
                    <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                    <div className="min-w-0 flex-1">
                      <p className="text-[11px] font-semibold uppercase text-text-muted">
                        Destination
                      </p>
                      <p className="break-words font-medium text-text-primary">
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
              <Card className="min-w-0 rounded-2xl">
                <CardHeader className="p-4 pb-3 sm:p-6 sm:pb-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <CardTitle className="text-lg font-bold sm:text-xl">
                        Book a Bike Ride
                      </CardTitle>
                      <p className="mt-0.5 text-xs text-text-secondary">
                        Pick a city, choose pickup &amp; drop-off, or tap the map.
                      </p>
                    </div>
                    {activeCities.length > 0 && (
                      <select
                        value={selectedCity?.slug || selectedCitySlug}
                        onChange={(e) => handleQuickCityJump(e.target.value)}
                        aria-label="Select active city"
                        className={cn(
                          "h-8 shrink-0 rounded-lg border border-surface-border bg-surface-secondary px-2.5 text-xs font-semibold text-text-primary focus-ring",
                          activeCities.length > 1 && activeCities.length <= 8 && "hidden sm:block"
                        )}
                      >
                        {activeCities.map((c) => (
                          <option key={c.id} value={c.slug}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {activeCities.length > 1 && activeCities.length <= 8 && (
                    <div className="no-scrollbar flex flex-nowrap gap-1.5 overflow-x-auto pt-2 sm:flex-wrap">
                      {activeCities.map((c) => {
                        const isSelected =
                          selectedCity?.id === c.id || selectedCitySlug === c.slug;
                        return (
                          <button
                            key={c.id}
                            type="button"
                            aria-pressed={isSelected}
                            onClick={() => handleQuickCityJump(c.slug)}
                            className={cn(
                              "shrink-0 rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors",
                              isSelected
                                ? "border-brand-500 bg-brand-500 text-white"
                                : "border-surface-border bg-surface-secondary text-text-secondary hover:border-brand-300 hover:text-text-primary"
                            )}
                          >
                            {c.name}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </CardHeader>

                <CardContent className="space-y-4 p-4 pt-0 sm:p-6 sm:pt-0">
                  {!citiesQuery.isLoading && activeCities.length === 0 && (
                    <div className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
                      <p className="font-semibold">
                        No operating cities are active yet.
                      </p>
                      <p className="mt-0.5 text-amber-900">
                        An administrator needs to Quick Launch a city in the Admin
                        Portal before rides can be booked.
                      </p>
                    </div>
                  )}

                  {/* Active Area / Locality Selector inside Selected City */}
                  {zoneQuickSuggestions.length > 1 && (
                    <div className="space-y-1.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                        Area in {selectedCity?.name || "City"} (Scopes nearby search)
                      </p>
                      <div className="no-scrollbar flex flex-nowrap gap-1.5 overflow-x-auto sm:flex-wrap">
                        <button
                          type="button"
                          onClick={() => handleSelectAreaZone(null)}
                          className={cn(
                            "shrink-0 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors",
                            !selectedZoneId
                              ? "border-slate-900 bg-slate-900 text-white"
                              : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
                          )}
                        >
                          All {selectedCity?.name || "Areas"}
                        </button>
                        {zoneQuickSuggestions.slice(0, 6).map((z) => {
                          const zId = z.place_id.replace(/^zone-/, "");
                          const active = selectedZoneId === zId;
                          return (
                            <button
                              key={z.place_id}
                              type="button"
                              onClick={() => handleSelectAreaZone(z)}
                              className={cn(
                                "shrink-0 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors",
                                active
                                  ? "border-brand-500 bg-brand-500 text-white"
                                  : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
                              )}
                            >
                              {z.main_text}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Rapido-style Connected Pickup -> Drop Card */}
                  <div
                    className={cn(
                      "relative min-w-0 rounded-2xl border border-surface-border bg-surface-secondary/50 p-2.5 sm:p-3",
                      (pickupText || destText) && "pr-10 sm:pr-11"
                    )}
                  >
                    {/* Swap Button */}
                    {(pickupText || destText) && (
                      <button
                        type="button"
                        onClick={handleSwapPickupAndDest}
                        title="Swap pickup and destination"
                        aria-label="Swap pickup and destination"
                        className="absolute right-2 top-1/2 z-10 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full border border-surface-border bg-white text-text-secondary shadow-sm transition-colors hover:border-brand-400 hover:text-brand-600 sm:right-2.5 sm:h-8 sm:w-8"
                      >
                        <ArrowUpDown className="h-3.5 w-3.5" />
                      </button>
                    )}

                    <div className="space-y-3">
                      <LocationSearchInput
                        mode="pickup"
                        label="Pickup"
                        placeholder="Search pickup landmark, sector, or colony..."
                        value={pickupText}
                        onChangeValue={setPickupText}
                        suggestions={pickupSuggestions}
                        isFetching={pickupAutocomplete.isFetching}
                        focused={pickupFocused}
                        onFocusChange={setPickupFocused}
                        selectModeActive={selectMode === "pickup"}
                        onToggleSelectMode={() =>
                          setSelectMode(selectMode === "pickup" ? null : "pickup")
                        }
                        onSelectPrediction={handleSelectPickupPrediction}
                        onClear={() => {
                          setPickupText("");
                          setPickupPoint(null);
                          setEstimate(null);
                          setRouteError(null);
                          setPickupFocused(true);
                        }}
                        onResolveTyped={() =>
                          void resolveTypedAddress(
                            pickupText,
                            pickupSuggestions,
                            handleSelectPickupPrediction,
                            (pt) => {
                              setPickupPoint(pt);
                              setPickupText(pt.label || "");
                            }
                          )
                        }
                        onUseGps={() => void handleDetectCurrentLocation()}
                        detectingGps={detectingGps}
                        gpsAccuracyLabel={formatAccuracyLabel(userGpsLocation?.accuracy)}
                        biasOrigin={biasOrigin}
                        selectedAreaName={selectedAreaZone?.main_text || selectedCity?.name}
                        pinButtonLabel="Pin"
                        className="h-10 bg-white text-base sm:text-sm"
                      />

                      <div className="border-t border-dashed border-surface-border" />

                      <LocationSearchInput
                        mode="dropoff"
                        label="Where to?"
                        placeholder="Search destination, metro, mall, or street..."
                        value={destText}
                        onChangeValue={setDestText}
                        suggestions={destSuggestions}
                        isFetching={destAutocomplete.isFetching}
                        focused={destFocused}
                        onFocusChange={setDestFocused}
                        selectModeActive={selectMode === "dropoff"}
                        onToggleSelectMode={() =>
                          setSelectMode(selectMode === "dropoff" ? null : "dropoff")
                        }
                        onSelectPrediction={handleSelectDestPrediction}
                        onClear={() => {
                          setDestText("");
                          setDestPoint(null);
                          setEstimate(null);
                          setRouteError(null);
                          setDestFocused(true);
                        }}
                        onResolveTyped={() =>
                          void resolveTypedAddress(
                            destText,
                            destSuggestions,
                            handleSelectDestPrediction,
                            (pt) => {
                              setDestPoint(pt);
                              setDestText(pt.label || "");
                            }
                          )
                        }
                        biasOrigin={biasOrigin}
                        selectedAreaName={selectedAreaZone?.main_text || selectedCity?.name}
                        pinButtonLabel="Pick on Map"
                        className="h-11 bg-white text-base font-medium shadow-sm sm:text-sm"
                      />
                    </div>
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
                          className="flex min-w-0 items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50/40"
                        >
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                            <Home className="h-4 w-4" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm font-semibold text-text-primary">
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
                          className="flex min-w-0 items-center gap-2 rounded-xl border border-dashed border-surface-border p-3 text-xs font-semibold text-text-secondary hover:border-brand-300 hover:text-brand-600"
                        >
                          <Home className="h-4 w-4 shrink-0" />
                          <span className="truncate">+ Set Home</span>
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
                          className="flex min-w-0 items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50/40"
                        >
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                            <Briefcase className="h-4 w-4" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm font-semibold text-text-primary">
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
                          className="flex min-w-0 items-center gap-2 rounded-xl border border-dashed border-surface-border p-3 text-xs font-semibold text-text-secondary hover:border-brand-300 hover:text-brand-600"
                        >
                          <Briefcase className="h-4 w-4 shrink-0" />
                          <span className="truncate">+ Set Work</span>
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
                    <div className="min-w-0 space-y-2 pt-1">
                      <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                        Recent Searches
                      </p>
                      <div className="min-w-0 divide-y divide-surface-border overflow-hidden rounded-xl border border-surface-border">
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
                            className="flex w-full min-w-0 items-start gap-3 p-3 text-left transition-colors hover:bg-surface-secondary"
                          >
                            <Clock className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
                            <div className="min-w-0 flex-1">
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

              {/* Multi-Vehicle Selector & Live Fare Estimate Card */}
              {pickupPoint && destPoint && (
                <Card
                  className={cn(
                    "min-w-0 rounded-2xl animate-slide-up",
                    multiEstimate && !multiEstimate.is_serviceable
                      ? "border-amber-300 bg-amber-50/50"
                      : "border-brand-200 bg-brand-50/20"
                  )}
                >
                  <CardHeader className="p-4 pb-3 sm:p-6 sm:pb-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Bike className="h-5 w-5 text-brand-500" />
                        Select Vehicle &amp; Fare
                      </CardTitle>
                      {multiEstimate?.is_serviceable && (
                        <div className="flex items-center gap-1.5">
                          {multiEstimate.city_name && (
                            <Badge variant="brand">
                              {multiEstimate.city_name}
                            </Badge>
                          )}
                          <span className="text-xs font-medium text-text-secondary">
                            {formatDistance(
                              estimate?.estimated_distance_km ??
                                multiEstimate.estimated_distance_km
                            )}{" "}
                            •{" "}
                            {formatDuration(
                              estimate?.estimated_duration_minutes ??
                                multiEstimate.estimated_duration_minutes
                            )}
                          </span>
                        </div>
                      )}
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-4 p-4 pt-0 sm:p-6 sm:pt-0">
                    {multiEstimateMutation.isPending &&
                    !multiEstimate &&
                    !routeError ? (
                      <div className="py-4">
                        <LoadingSpinner
                          size="sm"
                          label="Calculating road route & vehicle fares..."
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
                    ) : multiEstimate && !multiEstimate.is_serviceable ? (
                      (() => {
                        const msg = getFriendlyCoverageMessage(
                          estimate ?? buildEstimateFromCategory(multiEstimate, null),
                          activeCityNames
                        );
                        return (
                          <div className="space-y-3">
                            <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-white p-3.5 text-xs text-amber-950">
                              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                              <div className="space-y-1.5">
                                <p className="font-bold">{msg.title}</p>
                                <p className="text-amber-900">{msg.subtitle}</p>
                                {activeCities.length > 0 &&
                                  (multiEstimate.reason_code ===
                                    "PICKUP_OUTSIDE_SERVICE_ZONE" ||
                                    multiEstimate.reason_code ===
                                      "DROPOFF_OUTSIDE_SERVICE_ZONE") && (
                                    <div className="flex flex-wrap gap-2 pt-1">
                                      <button
                                        type="button"
                                        onClick={() =>
                                          handleQuickCityJump(
                                            selectedCity?.slug ||
                                              activeCities[0].slug
                                          )
                                        }
                                        className="font-semibold text-brand-700 underline hover:text-brand-800"
                                      >
                                        Start from{" "}
                                        {selectedCity?.name ||
                                          activeCities[0].name}
                                      </button>
                                    </div>
                                  )}
                              </div>
                            </div>
                            <Button size="lg" className="w-full" disabled>
                              Select Locations in Active City to Book
                            </Button>
                          </div>
                        );
                      })()
                    ) : multiEstimate && estimate ? (
                      <>
                        <VehicleSelector
                          categories={multiEstimate.categories}
                          selectedSlug={selectedCategorySlug}
                          onSelect={handleSelectVehicleCategory}
                        />

                        {estimate.is_bookable === false && (
                          <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                            <p>{estimate.validation_message}</p>
                          </div>
                        )}

                        <button
                          type="button"
                          onClick={() => setShowFareDetails((prev) => !prev)}
                          className="flex w-full items-center justify-between rounded-lg bg-white/80 px-3 py-1.5 text-xs font-semibold text-text-secondary hover:text-text-primary"
                        >
                          <span>
                            {showFareDetails
                              ? "Hide fare breakdown"
                              : "View transparent fare breakdown"}
                          </span>
                          {showFareDetails ? (
                            <ChevronUp className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                        </button>

                        {showFareDetails && (
                          <FareDisplay
                            baseFarePaise={estimate.base_fare_paise}
                            distanceFarePaise={estimate.distance_fare_paise}
                            timeFarePaise={estimate.time_fare_paise ?? 0}
                            bookingFeePaise={estimate.booking_fee_paise ?? 0}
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
                        )}

                        {/* Promo Code Bar */}
                        <form onSubmit={handleApplyPromo} className="space-y-1.5">
                          <div className="flex gap-2">
                            <Input
                              placeholder="Promo code (e.g. REISEN20)"
                              value={promoInput}
                              onChange={(e) => setPromoInput(e.target.value)}
                              leftIcon={<Tag className="h-3.5 w-3.5" />}
                              className="h-9 bg-white text-xs uppercase"
                            />
                            <Button
                              type="submit"
                              size="sm"
                              variant="secondary"
                              isLoading={multiEstimateMutation.isPending}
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
                          disabled={
                            !estimate.is_serviceable ||
                            estimate.is_bookable === false
                          }
                        >
                          {estimate.is_bookable === false
                            ? `${
                                selectedCategoryItem?.display_name || "Vehicle"
                              } Unavailable`
                            : `Book ${
                                selectedCategoryItem?.display_name ||
                                estimate.vehicle_category_name ||
                                "Bike"
                              } • ${formatINR(estimate.estimated_fare_paise)}`}
                        </Button>
                      </>
                    ) : null}
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>

        {/* Interactive OpenStreetMap / Leaflet Map (top on mobile, right on desktop) */}
        <div className="order-1 min-w-0 lg:order-2 lg:col-span-7">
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
            routeLoading={multiEstimateMutation.isPending}
            routeError={routeError}
            selectMode={activeRide ? null : selectMode}
            onMapSelect={async (lat, lng) => {
              if (activeRide) return;
              if (selectMode === "pickup") {
                setSelectMode(null);
                await updatePickupFromCoords(lat, lng);
              } else {
                setSelectMode(null);
                await updateDestFromCoords(lat, lng);
              }
            }}
            onPickupDragEnd={async (lat, lng) => {
              if (activeRide) return;
              await updatePickupFromCoords(lat, lng);
            }}
            onDestDragEnd={async (lat, lng) => {
              if (activeRide) return;
              await updateDestFromCoords(lat, lng);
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

      {/* 1-Time OTP-Verified Mobile Number Prompt for Google Riders Before Booking */}
      <Modal
        open={mobilePromptOpen}
        onOpenChange={setMobilePromptOpen}
        title="Verify Mobile Number for Pickup Call"
        description="Asked only once — enter & verify your 10-digit number with OTP so your Captain can call you at pickup."
      >
        <VerifyMobileOTPForm
          submitLabel="Verify & Book Ride"
          extraBusy={createRideMutation.isPending}
          onCancel={() => setMobilePromptOpen(false)}
          onVerified={async () => {
            setMobilePromptOpen(false);
            await submitRideBooking();
          }}
        />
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
