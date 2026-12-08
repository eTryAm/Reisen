"use client";

import * as React from "react";
import Link from "next/link";
import * as Switch from "@radix-ui/react-switch";
import {
  AlertTriangle,
  Bike,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  IndianRupee,
  KeyRound,
  MapPin,
  Navigation,
  Phone,
  Radio,
  RefreshCw,
  Route,
  Satellite,
  Star,
  User,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { CaptainStatusIndicator } from "@/components/shared/CaptainStatusIndicator";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { VehicleIllustration } from "@/components/shared/VehicleIllustration";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { CaptainNavigationMap } from "@/components/maps/CaptainNavigationMap";
import {
  useCalculateRoute,
  useMapsClientConfig,
} from "@/hooks/usePassenger";
import {
  useAcceptRideOffer,
  useCaptainActiveRide,
  useCaptainEarnings,
  useCaptainOffers,
  useCaptainProfile,
  useCaptainRideArrived,
  useCaptainRideArriving,
  useCaptainRideCancel,
  useCaptainRideComplete,
  useCaptainRideStart,
  useDeclineRideOffer,
  useToggleCaptainAvailability,
  useUpdateCaptainLocation,
} from "@/hooks/useCaptain";
import { useReisenSocket } from "@/hooks/useReisenSocket";
import { CaptainRideOffer, RouteStep } from "@/types";
import { cn, formatDistance, formatDuration, formatINR } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

function formatStepDistance(meters: number): string {
  if (!meters || meters <= 0) return "";
  if (meters < 1000) return `${Math.round(meters)} m`;
  return `${(meters / 1000).toFixed(1)} km`;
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

const ACTIVE_STEPS = [
  { key: "CAPTAIN_ASSIGNED", label: "Assigned" },
  { key: "CAPTAIN_ARRIVING", label: "Heading to Pickup" },
  { key: "CAPTAIN_ARRIVED", label: "Arrived" },
  { key: "IN_PROGRESS", label: "In Progress" },
] as const;

function OfferCard({
  offer,
  onAccept,
  onDecline,
  onPreview,
  isPreviewed,
  accepting,
  declining,
}: {
  offer: CaptainRideOffer;
  onAccept: (requestId: string) => void;
  onDecline: (requestId: string) => void;
  onPreview: (requestId: string) => void;
  isPreviewed: boolean;
  accepting: boolean;
  declining: boolean;
}) {
  const [secondsLeft, setSecondsLeft] = React.useState(
    Math.max(0, Math.round(offer.seconds_remaining))
  );

  React.useEffect(() => {
    setSecondsLeft(Math.max(0, Math.round(offer.seconds_remaining)));
  }, [offer.seconds_remaining, offer.request_id]);

  React.useEffect(() => {
    if (secondsLeft <= 0) return;
    const t = setInterval(() => setSecondsLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(t);
  }, [secondsLeft]);

  const totalWindow = Math.max(30, offer.seconds_remaining);
  const circumference = 2 * Math.PI * 22;
  const strokeDashoffset =
    circumference - (Math.min(secondsLeft, totalWindow) / totalWindow) * circumference;

  return (
    <Card
      className={cn(
        "border-2 shadow-hover animate-slide-up transition-colors",
        isPreviewed ? "border-brand-500" : "border-brand-200"
      )}
    >
      <CardHeader className="flex flex-row items-center justify-between pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="brand">
              {offer.vehicle_category_name || "Bike"} Offer
            </Badge>
            {offer.city_name && (
              <Badge variant="default">{offer.city_name}</Badge>
            )}
            <button
              type="button"
              onClick={() => onPreview(offer.request_id)}
              className={cn(
                "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition-colors",
                isPreviewed
                  ? "bg-brand-100 text-brand-700"
                  : "bg-surface-secondary text-text-secondary hover:text-brand-600"
              )}
            >
              <Route className="h-3 w-3" />
              {isPreviewed ? "Route Shown on Map" : "Show Route on Map"}
            </button>
          </div>
          <CardTitle className="mt-2 text-xl">
            Estimated Earning: {formatINR(offer.estimated_earning_paise)}
          </CardTitle>
          <p className="text-xs text-text-secondary">
            Passenger: {offer.passenger_masked_name} • Total Fare:{" "}
            {formatINR(offer.estimated_fare_paise)}
          </p>
        </div>

        <div className="relative flex h-14 w-14 shrink-0 items-center justify-center">
          <svg className="h-14 w-14 -rotate-90" viewBox="0 0 52 52">
            <circle
              cx="26"
              cy="26"
              r="22"
              fill="none"
              stroke="#fed7aa"
              strokeWidth="4"
            />
            <circle
              cx="26"
              cy="26"
              r="22"
              fill="none"
              stroke="#f97316"
              strokeWidth="4"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
            />
          </svg>
          <span className="absolute text-xs font-bold text-brand-600">
            {secondsLeft}s
          </span>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="grid gap-3 rounded-xl bg-surface-secondary p-4 sm:grid-cols-3">
          <div>
            <p className="text-xs font-medium text-text-muted">Pickup</p>
            <p className="mt-0.5 text-sm font-semibold text-text-primary">
              {offer.pickup_address}
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-text-muted">Destination</p>
            <p className="mt-0.5 text-sm font-semibold text-text-primary">
              {offer.destination_address}
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-text-muted">Distance &amp; ETA</p>
            <p className="mt-0.5 text-sm font-semibold text-text-primary">
              {formatDistance(offer.estimated_distance_km)} •{" "}
              {formatDuration(offer.estimated_duration_minutes)}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Button
            variant="outline"
            size="lg"
            disabled={accepting || declining}
            isLoading={declining}
            onClick={() => onDecline(offer.request_id)}
            leftIcon={<XCircle className="h-5 w-5 text-status-error" />}
          >
            Decline
          </Button>
          <Button
            size="lg"
            disabled={accepting || declining || secondsLeft === 0}
            isLoading={accepting}
            onClick={() => onAccept(offer.request_id)}
            leftIcon={<CheckCircle2 className="h-5 w-5" />}
          >
            Accept Ride
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

export default function CaptainDashboardPage() {
  const profileQuery = useCaptainProfile();
  const earningsQuery = useCaptainEarnings();
  const activeRideQuery = useCaptainActiveRide();

  const profile = profileQuery.data;
  const activeRide = activeRideQuery.data ?? null;
  const isApproved = profile?.status === "approved";
  const isOnline = Boolean(profile?.is_online);

  const offersQuery = useCaptainOffers(isOnline && isApproved && !activeRide);

  const toggleAvailability = useToggleCaptainAvailability();
  const updateLocation = useUpdateCaptainLocation();
  const acceptOffer = useAcceptRideOffer();
  const declineOffer = useDeclineRideOffer();
  const markArriving = useCaptainRideArriving();
  const markArrived = useCaptainRideArrived();
  const startRide = useCaptainRideStart();
  const completeRide = useCaptainRideComplete();
  const cancelRide = useCaptainRideCancel();

  const lastOfferToastRef = React.useRef<string | null>(null);

  const { isConnected, sendJson } = useReisenSocket({
    enabled: Boolean(profile),
    onEvent: (ev) => {
      if (ev.type === "new_ride_offer" && ev.request_id) {
        const reqId = String(ev.request_id);
        if (lastOfferToastRef.current !== reqId) {
          lastOfferToastRef.current = reqId;
          const fareText =
            typeof ev.estimated_fare_paise === "number"
              ? ` • Est. Fare ${formatINR(ev.estimated_fare_paise)}`
              : "";
          toast.success(
            `New bike ride offer${fareText}`,
            ev.pickup_address
              ? `${ev.pickup_address} → ${ev.destination_address || "Destination"}`
              : "Tap Accept Ride on your dashboard."
          );
        }
      } else if (ev.type === "captain_status_updated") {
        if (ev.status === "approved") {
          toast.success(
            "Captain Account Approved!",
            "You can now toggle Online to start receiving ride offers."
          );
        } else if (ev.status === "rejected" || ev.status === "suspended") {
          toast.warning(
            `Captain account ${ev.status}`,
            "Check your notifications for details."
          );
        }
      } else if (ev.type === "ride_status_update") {
        if (ev.status === "CANCELLED_BY_PASSENGER") {
          toast.warning(
            "Passenger cancelled the ride",
            "You are available for new ride offers."
          );
        } else if (ev.status === "CANCELLED_BY_ADMIN") {
          toast.warning(
            "Ride cancelled by administration",
            "An operations admin ended this ride."
          );
        }
      }
    },
  });

  const mapsConfigQuery = useMapsClientConfig();
  const calculateRoute = useCalculateRoute();
  const [pinInput, setPinInput] = React.useState("");
  const [actualDistanceInput, setActualDistanceInput] = React.useState("");
  const [cancelOpen, setCancelOpen] = React.useState(false);
  const [cancelReason, setCancelReason] = React.useState("");
  const [captainGps, setCaptainGps] = React.useState<{
    lat: number;
    lng: number;
    accuracy?: number;
  } | null>(null);
  const [gpsState, setGpsState] = React.useState<
    "idle" | "active" | "denied" | "low_accuracy" | "unavailable"
  >("idle");
  const [navRouteCoords, setNavRouteCoords] = React.useState<number[][] | null>(
    null
  );
  const [navRouteMeta, setNavRouteMeta] = React.useState<{
    distanceKm: number;
    durationMinutes: number;
    steps: RouteStep[];
    leg: "pickup" | "dropoff";
    updatedAt: string;
  } | null>(null);
  const [showRoadmapSteps, setShowRoadmapSteps] = React.useState(false);
  const [selectedOfferId, setSelectedOfferId] = React.useState<string | null>(
    null
  );

  // Use live browser GPS if available, otherwise fall back to last persisted captain coords
  const effectiveCaptainLoc = React.useMemo(() => {
    if (captainGps) return captainGps;
    if (
      profile?.current_latitude != null &&
      profile?.current_longitude != null
    ) {
      return {
        lat: profile.current_latitude,
        lng: profile.current_longitude,
      };
    }
    return null;
  }, [captainGps, profile?.current_latitude, profile?.current_longitude]);

  // Watch & throttle live GPS pings while online (configurable interval + movement threshold)
  const { mutate: postLocation } = updateLocation;
  const activeRideId = activeRide?.ride_id ?? null;
  const trackingIntervalMs =
    (mapsConfigQuery.data?.captain_location_interval_seconds ?? 8) * 1000;
  const minMoveMeters = mapsConfigQuery.data?.captain_min_move_meters ?? 25;
  const lastEmittedRef = React.useRef<{
    lat: number;
    lng: number;
    ts: number;
    rideId: string | null;
  } | null>(null);

  React.useEffect(() => {
    if (!isOnline || !isApproved) {
      setGpsState("idle");
      return;
    }
    if (typeof window === "undefined" || !navigator.geolocation) {
      setGpsState("unavailable");
      return;
    }

    const emitPosition = (pos: GeolocationPosition, force = false) => {
      const lat = Number(pos.coords.latitude.toFixed(6));
      const lng = Number(pos.coords.longitude.toFixed(6));
      const acc = pos.coords.accuracy;
      const now = Date.now();
      const prev = lastEmittedRef.current;

      // Ignore coarse cell/IP jumps (>250m) if we recently recorded a tighter reading (<15s ago)
      if (!force && acc > 250 && prev && now - prev.ts < 15000) {
        return;
      }

      setCaptainGps({ lat, lng, accuracy: acc });
      setGpsState(acc > 150 ? "low_accuracy" : "active");

      const movedM = prev
        ? haversineMeters(prev.lat, prev.lng, lat, lng)
        : Infinity;
      const elapsedMs = prev ? now - prev.ts : Infinity;

      if (
        !force &&
        prev?.rideId === activeRideId &&
        movedM < minMoveMeters &&
        elapsedMs < trackingIntervalMs
      ) {
        return;
      }

      lastEmittedRef.current = { lat, lng, ts: now, rideId: activeRideId };
      const payload = {
        type: "captain:location:update",
        latitude: lat,
        longitude: lng,
        accuracy_meters: acc,
        ...(pos.coords.speed != null && pos.coords.speed >= 0
          ? { speed_kmh: Number((pos.coords.speed * 3.6).toFixed(1)) }
          : {}),
        ...(pos.coords.heading != null && !Number.isNaN(pos.coords.heading)
          ? { bearing: pos.coords.heading }
          : {}),
        ...(activeRideId ? { ride_id: activeRideId } : {}),
      };

      const sentWs = sendJson(payload);
      if (!sentWs) {
        postLocation({
          latitude: lat,
          longitude: lng,
          accuracy_meters: acc,
          ride_id: activeRideId,
        });
      }
    };

    const handleGpsError = (err: GeolocationPositionError) => {
      if (err.code === err.PERMISSION_DENIED) {
        setGpsState("denied");
      } else {
        setGpsState("unavailable");
      }
    };

    navigator.geolocation.getCurrentPosition(
      (pos) => emitPosition(pos, true),
      handleGpsError,
      { enableHighAccuracy: true, maximumAge: 0, timeout: 10000 }
    );

    const watchId = navigator.geolocation.watchPosition(
      (pos) => emitPosition(pos, false),
      handleGpsError,
      { enableHighAccuracy: true, maximumAge: 0, timeout: 12000 }
    );

    return () => {
      navigator.geolocation.clearWatch(watchId);
    };
  }, [
    isOnline,
    isApproved,
    activeRideId,
    trackingIntervalMs,
    minMoveMeters,
    sendJson,
    postLocation,
  ]);

  // Dynamically fetch live turn-by-turn road navigation leg as Captain moves
  const { mutateAsync: fetchNavRoute } = calculateRoute;
  const lastRouteReqRef = React.useRef<{
    rideId: string;
    status: string;
    lat: number;
    lng: number;
  } | null>(null);
  React.useEffect(() => {
    if (!activeRide) {
      lastRouteReqRef.current = null;
      setNavRouteCoords(null);
      setNavRouteMeta(null);
      setShowRoadmapSteps(false);
      return;
    }

    const isDropoffLeg = activeRide.status === "IN_PROGRESS";
    const leg: "pickup" | "dropoff" = isDropoffLeg ? "dropoff" : "pickup";
    const targetLat = isDropoffLeg
      ? activeRide.destination_latitude
      : activeRide.pickup_latitude;
    const targetLng = isDropoffLeg
      ? activeRide.destination_longitude
      : activeRide.pickup_longitude;

    if (!effectiveCaptainLoc) {
      if (isDropoffLeg) {
        setNavRouteCoords(activeRide.route_coordinates ?? null);
        setNavRouteMeta({
          distanceKm: activeRide.estimated_distance_km,
          durationMinutes: activeRide.estimated_duration_minutes,
          steps: [],
          leg,
          updatedAt: new Date().toLocaleTimeString("en-IN", {
            hour: "2-digit",
            minute: "2-digit",
          }),
        });
      }
      return;
    }

    const distM = haversineMeters(
      effectiveCaptainLoc.lat,
      effectiveCaptainLoc.lng,
      targetLat,
      targetLng
    );

    if (distM < 60) {
      setNavRouteCoords(isDropoffLeg ? activeRide.route_coordinates ?? null : null);
      setNavRouteMeta({
        distanceKm: Number((distM / 1000).toFixed(2)),
        durationMinutes: 1,
        steps: [
          {
            instruction: isDropoffLeg
              ? "You have arrived near the Drop-off pin"
              : "You have arrived at Pickup — ask passenger for 4-digit PIN",
            street_name: null,
            distance_meters: Math.round(distM),
            duration_seconds: 15,
          },
        ],
        leg,
        updatedAt: new Date().toLocaleTimeString("en-IN", {
          hour: "2-digit",
          minute: "2-digit",
        }),
      });
      return;
    }

    const prevReq = lastRouteReqRef.current;
    const movedEnough =
      !prevReq ||
      prevReq.rideId !== activeRide.ride_id ||
      prevReq.status !== activeRide.status ||
      haversineMeters(
        prevReq.lat,
        prevReq.lng,
        effectiveCaptainLoc.lat,
        effectiveCaptainLoc.lng
      ) >= 55;

    if (!movedEnough) return;
    lastRouteReqRef.current = {
      rideId: activeRide.ride_id,
      status: activeRide.status,
      lat: effectiveCaptainLoc.lat,
      lng: effectiveCaptainLoc.lng,
    };

    let cancelled = false;
    fetchNavRoute({
      pickup: {
        latitude: effectiveCaptainLoc.lat,
        longitude: effectiveCaptainLoc.lng,
      },
      destination: { latitude: targetLat, longitude: targetLng },
    })
      .then((res) => {
        if (cancelled) return;
        setNavRouteCoords(res.route_coordinates);
        setNavRouteMeta({
          distanceKm: res.distance_km,
          durationMinutes: res.duration_minutes,
          steps: res.steps ?? [],
          leg,
          updatedAt: new Date().toLocaleTimeString("en-IN", {
            hour: "2-digit",
            minute: "2-digit",
          }),
        });
      })
      .catch(() => {
        // Fallback smoothly using known trip route or straight-line ETA
      });

    return () => {
      cancelled = true;
    };
  }, [activeRide, effectiveCaptainLoc, fetchNavRoute]);

  const handleToggleOnline = (checked: boolean) => {
    if (checked && !isApproved) {
      toast.error(
        "Approval required",
        profile?.online_block_reason ||
          "Complete onboarding and await admin verification."
      );
      return;
    }
    if (typeof window !== "undefined" && navigator.geolocation && checked) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          toggleAvailability.mutate({
            is_online: checked,
            latitude: Number(pos.coords.latitude.toFixed(6)),
            longitude: Number(pos.coords.longitude.toFixed(6)),
          });
        },
        () => {
          toggleAvailability.mutate({ is_online: checked });
        },
        { timeout: 4000 }
      );
    } else {
      toggleAvailability.mutate({ is_online: checked });
    }
  };

  const handlePingLocationNow = () => {
    if (typeof window !== "undefined" && navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = Number(pos.coords.latitude.toFixed(6));
          const lng = Number(pos.coords.longitude.toFixed(6));
          setCaptainGps({ lat, lng, accuracy: pos.coords.accuracy });
          setGpsState(pos.coords.accuracy > 150 ? "low_accuracy" : "active");
          updateLocation.mutate(
            {
              latitude: lat,
              longitude: lng,
              accuracy_meters: pos.coords.accuracy,
              ride_id: activeRide?.ride_id ?? null,
            },
            {
              onSuccess: () => toast.success("GPS location updated"),
            }
          );
        },
        () => {
          toast.error(
            "GPS unavailable",
            "Allow browser location permission to share live coordinates."
          );
        },
        { enableHighAccuracy: true, timeout: 8000 }
      );
    }
  };

  const handleStartRide = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRide) return;
    const cleanPin = pinInput.replace(/\D/g, "").slice(0, 4);
    if (cleanPin.length !== 4) {
      toast.error("Enter the 4-digit Start-Ride PIN from the passenger.");
      return;
    }
    await startRide.mutateAsync({
      rideOrRequestId: activeRide.ride_id || activeRide.request_id,
      otp: cleanPin,
    });
    setPinInput("");
  };

  const handleCompleteRide = async () => {
    if (!activeRide) return;
    const dist = actualDistanceInput.trim()
      ? Number(actualDistanceInput)
      : undefined;
    await completeRide.mutateAsync({
      rideOrRequestId: activeRide.ride_id || activeRide.request_id,
      actualDistanceKm: dist && !Number.isNaN(dist) ? dist : undefined,
    });
    setActualDistanceInput("");
  };

  const handleConfirmCancel = async () => {
    if (!activeRide) return;
    await cancelRide.mutateAsync({
      rideOrRequestId: activeRide.ride_id || activeRide.request_id,
      reason: cancelReason.trim() || undefined,
    });
    setCancelOpen(false);
    setCancelReason("");
  };

  if (profileQuery.isLoading) {
    return (
      <div className="py-16">
        <LoadingSpinner label="Loading captain dashboard..." />
      </div>
    );
  }

  if (profileQuery.isError) {
    return (
      <Card className="mx-auto max-w-3xl border-red-200 bg-red-50/40">
        <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
          <AlertTriangle className="h-8 w-8 text-status-error" />
          <p className="text-base font-semibold text-text-primary">
            Unable to load Captain profile
          </p>
          <p className="text-sm text-text-secondary">
            {extractApiErrorMessage(profileQuery.error)}
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => profileQuery.refetch()}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const offers = offersQuery.data ?? [];
  const earnings = earningsQuery.data;

  const activeStepIdx = activeRide
    ? Math.max(
        0,
        ACTIVE_STEPS.findIndex((s) => s.key === activeRide.status)
      )
    : 0;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Captain Dashboard
          </h1>
          <p className="text-sm text-text-secondary">
            Manage availability, incoming ride offers, and live trips.
          </p>
        </div>

        <Button
          size="sm"
          variant="outline"
          onClick={handlePingLocationNow}
          isLoading={updateLocation.isPending}
          leftIcon={<Satellite className="h-4 w-4 text-brand-500" />}
        >
          Update GPS Ping
        </Button>
      </div>

      {/* Onboarding Checklist if not approved */}
      {profile && !isApproved && (
        <Card className="border-amber-300 bg-amber-50/60">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 pb-3">
            <CardTitle className="flex items-center gap-2 text-base text-amber-950">
              <AlertTriangle className="h-5 w-5 text-amber-600" />
              Complete Captain Onboarding to Go Online
            </CardTitle>
            <Link href="/captain/profile">
              <Button size="sm">Complete Onboarding (1 Page)</Button>
            </Link>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="grid gap-2.5 sm:grid-cols-3">
              <Link
                href="/captain/profile#step-profile"
                className="flex items-center justify-between rounded-xl border border-amber-200 bg-white p-3.5 hover:border-brand-400"
              >
                <span className="font-medium">1. Profile, Mobile &amp; City</span>
                <Badge
                  variant={
                    profile.city_id && profile.full_name && profile.mobile_number
                      ? "success"
                      : "warning"
                  }
                >
                  {profile.city_id && profile.full_name && profile.mobile_number
                    ? "Done"
                    : "Required"}
                </Badge>
              </Link>
              <Link
                href="/captain/profile#step-vehicle"
                className="flex items-center justify-between rounded-xl border border-amber-200 bg-white p-3.5 hover:border-brand-400"
              >
                <span className="font-medium">2. Register Bike</span>
                <Badge
                  variant={
                    (profile.vehicles?.length ?? 0) > 0 ? "success" : "warning"
                  }
                >
                  {(profile.vehicles?.length ?? 0) > 0 ? "Done" : "Required"}
                </Badge>
              </Link>
              <Link
                href="/captain/documents"
                className="flex items-center justify-between rounded-xl border border-amber-200 bg-white p-3.5 hover:border-brand-400"
              >
                <span className="font-medium">3. Aadhaar, DL / Declaration</span>
                <Badge
                  variant={profile.kyc_complete ? "success" : "warning"}
                >
                  {profile.kyc_complete
                    ? "Complete"
                    : `${profile.documents?.length ?? 0} uploaded`}
                </Badge>
              </Link>
            </div>
            <p className="text-xs text-amber-900">
              Current status:{" "}
              <strong className="capitalize">
                {profile.status.replace("_", " ")}
              </strong>
              {profile.online_block_reason
                ? ` — ${profile.online_block_reason}`
                : ""}{" "}
              (Upload Aadhaar Front &amp; Back, Driving Licence or No-Licence Statement, and accept the declaration on KYC Documents).
            </p>
          </CardContent>
        </Card>
      )}

      {/* Status Card */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="flex items-center gap-4">
            <Switch.Root
              checked={isOnline}
              disabled={toggleAvailability.isPending}
              onCheckedChange={handleToggleOnline}
              aria-label="Toggle online status"
              className={cn(
                "relative h-8 w-14 cursor-pointer rounded-full transition-colors focus-ring disabled:opacity-50",
                isOnline ? "bg-captain-online" : "bg-slate-300"
              )}
            >
              <Switch.Thumb
                className={cn(
                  "block h-6 w-6 rounded-full bg-white shadow transition-transform",
                  isOnline ? "translate-x-7" : "translate-x-1"
                )}
              />
            </Switch.Root>
            <div>
              <p className="text-base font-semibold text-text-primary">
                {isOnline ? "Online & Accepting Rides" : "Offline"}
              </p>
              <CaptainStatusIndicator
                status={
                  !isOnline ? "offline" : activeRide ? "busy" : "online"
                }
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {(() => {
              const activeVeh =
                profile?.vehicles?.find((v) => v.is_active) ??
                profile?.vehicles?.[0];
              if (!activeVeh) return null;
              return (
                <Link
                  href="/captain/profile#step-vehicle"
                  className="inline-flex items-center gap-1.5 rounded-full border border-surface-border bg-surface-secondary px-2.5 py-1 text-xs font-semibold text-text-primary hover:border-brand-300"
                  title="Manage or switch active vehicle category"
                >
                  <VehicleIllustration
                    iconKey={activeVeh.vehicle_category_slug || "bike"}
                    className="h-4 w-5"
                  />
                  <span>{activeVeh.vehicle_category_name || "Bike"}</span>
                  <span className="font-mono text-[10px] text-text-muted">
                    {activeVeh.registration_number}
                  </span>
                </Link>
              );
            })()}
            {profile?.city_name && (
              <Badge variant="brand">{profile.city_name}</Badge>
            )}
            <Badge variant={isConnected ? "success" : "default"}>
              <Radio className="h-3 w-3" />
              {isConnected ? "Socket Connected" : "Reconnecting..."}
            </Badge>
            <Badge
              variant={
                gpsState === "denied" || gpsState === "unavailable"
                  ? "error"
                  : gpsState === "low_accuracy"
                  ? "warning"
                  : "info"
              }
            >
              <Satellite className="h-3 w-3" />
              {gpsState === "denied"
                ? "GPS Permission Denied"
                : gpsState === "low_accuracy"
                ? "Low GPS Accuracy"
                : captainGps
                ? `${captainGps.lat.toFixed(4)}, ${captainGps.lng.toFixed(4)}`
                : profile?.current_latitude != null
                ? `${profile.current_latitude.toFixed(4)}, ${profile.current_longitude?.toFixed(4)}`
                : "GPS Pending"}
            </Badge>
          </div>
          {isOnline && (
            <p className="w-full text-[11px] text-text-muted">
              {gpsState === "denied"
                ? "Location permission is blocked in your browser — allow GPS access so riders & your live roadmap update automatically."
                : "Live GPS updates continuously while this tab stays open and dynamically recalculates your road path."}
            </p>
          )}
        </CardContent>
      </Card>

      {/* Captain Live Dynamic Roadmap & Offer Map */}
      {(isOnline || activeRide) && (
        <Card className="overflow-hidden border-2 border-slate-200">
          <CardHeader className="flex flex-wrap flex-row items-center justify-between gap-2 pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <Navigation className="h-4 w-4 text-brand-500" />
              {activeRide
                ? activeRide.status === "IN_PROGRESS"
                  ? "Dynamic Roadmap to Drop-off"
                  : "Dynamic Roadmap to Pickup"
                : "Live Area & Incoming Ride Route Preview"}
            </CardTitle>
            <div className="flex items-center gap-2">
              {navRouteMeta?.updatedAt && activeRide && (
                <span className="text-[11px] text-text-muted">
                  Synced {navRouteMeta.updatedAt}
                </span>
              )}
              {calculateRoute.isPending && (
                <Badge variant="brand">Recalculating route...</Badge>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-3 p-0 px-5 pb-5">
            {activeRide && (
              <div className="rounded-xl bg-slate-950 p-3.5 text-white shadow-sm space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className={cn(
                        "h-2.5 w-2.5 shrink-0 rounded-full",
                        activeRide.status === "IN_PROGRESS"
                          ? "bg-brand-400"
                          : "bg-blue-400"
                      )}
                    />
                    <p className="truncate text-xs font-semibold text-slate-200">
                      {activeRide.status === "IN_PROGRESS"
                        ? `Drop-off: ${activeRide.destination_address}`
                        : `Pickup: ${activeRide.pickup_address}`}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="rounded-lg bg-brand-500/20 px-2.5 py-1 text-xs font-bold text-brand-300">
                      {formatDistance(
                        navRouteMeta?.distanceKm ??
                          activeRide.estimated_distance_km
                      )}{" "}
                      •{" "}
                      {formatDuration(
                        navRouteMeta?.durationMinutes ??
                          activeRide.estimated_duration_minutes
                      )}
                    </span>
                  </div>
                </div>

                {navRouteMeta?.steps && navRouteMeta.steps.length > 0 ? (
                  <div className="space-y-2 border-t border-slate-800 pt-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 text-xs">
                        <Route className="h-4 w-4 shrink-0 text-brand-400" />
                        <span className="font-semibold text-white">
                          Next: {navRouteMeta.steps[0].instruction}
                        </span>
                        {navRouteMeta.steps[0].distance_meters > 0 && (
                          <span className="text-slate-400">
                            ({formatStepDistance(navRouteMeta.steps[0].distance_meters)})
                          </span>
                        )}
                      </div>
                      {navRouteMeta.steps.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setShowRoadmapSteps((p) => !p)}
                          className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1 text-[11px] font-semibold text-brand-300 hover:bg-slate-700"
                        >
                          {showRoadmapSteps
                            ? "Hide Steps"
                            : `Roadmap (${navRouteMeta.steps.length} steps)`}
                          {showRoadmapSteps ? (
                            <ChevronUp className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                        </button>
                      )}
                    </div>

                    {showRoadmapSteps && (
                      <ol className="max-h-48 space-y-1.5 overflow-y-auto rounded-lg bg-slate-900/90 p-2.5 text-xs">
                        {navRouteMeta.steps.map((st, idx) => (
                          <li
                            key={`${idx}-${st.instruction}`}
                            className="flex items-start justify-between gap-3 border-b border-slate-800/70 pb-1.5 last:border-0 last:pb-0"
                          >
                            <span className="text-slate-200">
                              <strong className="mr-1.5 text-brand-400">
                                {idx + 1}.
                              </strong>
                              {st.instruction}
                            </span>
                            {st.distance_meters > 0 && (
                              <span className="shrink-0 font-mono text-[11px] text-slate-400">
                                {formatStepDistance(st.distance_meters)}
                              </span>
                            )}
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                ) : !effectiveCaptainLoc ? (
                  <p className="border-t border-slate-800 pt-2 text-[11px] text-amber-300">
                    Waiting for GPS signal to plot turn-by-turn path from your bike to{" "}
                    {activeRide.status === "IN_PROGRESS" ? "drop-off" : "pickup"}. Tap &ldquo;Update GPS Ping&rdquo; above if prompted.
                  </p>
                ) : null}
              </div>
            )}

            <CaptainNavigationMap
              captainLocation={effectiveCaptainLoc}
              activeRide={activeRide}
              offers={offers}
              selectedOfferId={selectedOfferId}
              routeCoordinates={navRouteCoords}
              remainingDistanceKm={navRouteMeta?.distanceKm ?? null}
              remainingDurationMinutes={navRouteMeta?.durationMinutes ?? null}
            />
          </CardContent>
        </Card>
      )}

      {/* Today's Summary */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
              <Bike className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-text-secondary">
                Rides Completed Today
              </p>
              <p className="text-2xl font-bold text-text-primary">
                {earnings?.today_rides_count ?? 0}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-green-50 text-status-success">
              <IndianRupee className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-text-secondary">
                Earnings Today
              </p>
              <p className="text-2xl font-bold text-text-primary">
                {formatINR(earnings?.today_earned_paise ?? 0)}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-status-info">
              <Clock className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-text-secondary">
                Total Lifetime Rides
              </p>
              <p className="text-2xl font-bold text-text-primary">
                {profile?.total_rides ?? 0}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Active Ride Card */}
      {activeRide && (
        <Card className="border-2 border-status-success shadow-hover animate-slide-up">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 pb-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-text-primary">
                <User className="h-5 w-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle className="text-lg">
                    Passenger: {activeRide.passenger_masked_name}
                  </CardTitle>
                  <Badge variant="brand">
                    {activeRide.vehicle_category_name || "Bike"}
                  </Badge>
                </div>
                <p className="flex items-center gap-2 text-xs text-text-secondary">
                  {activeRide.passenger_rating != null && (
                    <span className="inline-flex items-center gap-1 font-medium text-amber-600">
                      <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
                      {activeRide.passenger_rating.toFixed(1)}
                    </span>
                  )}
                  <span>
                    • Est. Fare {formatINR(activeRide.estimated_fare_paise)}
                  </span>
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {activeRide.passenger_mobile_number ? (
                <a
                  href={`tel:${activeRide.passenger_mobile_number}`}
                  className="inline-flex items-center gap-1.5 rounded-full bg-green-50 px-3 py-1.5 text-xs font-semibold text-status-success transition-colors hover:bg-green-100"
                  title={`Call passenger ${activeRide.passenger_mobile_number}`}
                >
                  <Phone className="h-3.5 w-3.5" />
                  Call Passenger
                </a>
              ) : (
                <span className="rounded-full bg-surface-secondary px-2.5 py-1 text-[11px] font-medium text-text-muted">
                  No phone added
                </span>
              )}
              <StatusBadge status={activeRide.status} />
            </div>
          </CardHeader>

          <CardContent className="space-y-5">
            {/* 4-Stage Progress Bar */}
            <div className="grid grid-cols-4 gap-2">
              {ACTIVE_STEPS.map((step, idx) => (
                <div key={step.key} className="space-y-1.5">
                  <div
                    className={cn(
                      "h-1.5 rounded-full transition-colors",
                      idx <= activeStepIdx
                        ? "bg-status-success"
                        : "bg-surface-border"
                    )}
                  />
                  <p
                    className={cn(
                      "text-[11px] font-medium",
                      idx <= activeStepIdx
                        ? "text-text-primary"
                        : "text-text-muted"
                    )}
                  >
                    {step.label}
                  </p>
                </div>
              ))}
            </div>

            <div className="space-y-2 rounded-xl bg-surface-secondary p-4 text-sm">
              <div className="flex items-start gap-2.5">
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-status-success" />
                <div>
                  <span className="text-xs font-medium text-text-muted">
                    Pickup:
                  </span>{" "}
                  <span className="font-medium text-text-primary">
                    {activeRide.pickup_address}
                  </span>
                </div>
              </div>
              <div className="flex items-start gap-2.5">
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                <div>
                  <span className="text-xs font-medium text-text-muted">
                    Drop-off:
                  </span>{" "}
                  <span className="font-medium text-text-primary">
                    {activeRide.destination_address}
                  </span>
                </div>
              </div>
            </div>

            {/* Stage Actions */}
            {activeRide.status === "CAPTAIN_ARRIVED" && (
              <form
                onSubmit={handleStartRide}
                className="flex flex-col gap-3 rounded-xl border border-brand-200 bg-brand-50/40 p-4 sm:flex-row sm:items-end"
              >
                <div className="flex-1">
                  <Input
                    label="Passenger Start-Ride PIN (4 digits)"
                    placeholder="Ask passenger for 4-digit PIN"
                    inputMode="numeric"
                    maxLength={4}
                    value={pinInput}
                    onChange={(e) =>
                      setPinInput(e.target.value.replace(/\D/g, "").slice(0, 4))
                    }
                    leftIcon={<KeyRound className="h-4 w-4 text-brand-500" />}
                    required
                  />
                </div>
                <Button
                  type="submit"
                  size="lg"
                  isLoading={startRide.isPending}
                  disabled={pinInput.length !== 4}
                >
                  Verify PIN &amp; Start Ride
                </Button>
              </form>
            )}

            {activeRide.status === "IN_PROGRESS" && (
              <div className="flex flex-col gap-3 rounded-xl border border-green-200 bg-green-50/40 p-4 sm:flex-row sm:items-end">
                <div className="flex-1">
                  <Input
                    label="Actual Distance (km, optional)"
                    type="number"
                    step="0.1"
                    placeholder={String(activeRide.estimated_distance_km)}
                    value={actualDistanceInput}
                    onChange={(e) => setActualDistanceInput(e.target.value)}
                  />
                </div>
                <Button
                  size="lg"
                  onClick={handleCompleteRide}
                  isLoading={completeRide.isPending}
                  leftIcon={<CheckCircle2 className="h-5 w-5" />}
                >
                  Complete Ride
                </Button>
              </div>
            )}

            <div className="flex flex-wrap gap-3">
              {(() => {
                const destLat =
                  activeRide.status === "IN_PROGRESS"
                    ? activeRide.destination_latitude
                    : activeRide.pickup_latitude;
                const destLng =
                  activeRide.status === "IN_PROGRESS"
                    ? activeRide.destination_longitude
                    : activeRide.pickup_longitude;
                const startLat = effectiveCaptainLoc?.lat;
                const startLng = effectiveCaptainLoc?.lng;
                const osmHref =
                  startLat != null && startLng != null
                    ? `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${startLat}%2C${startLng}%3B${destLat}%2C${destLng}`
                    : `https://www.openstreetmap.org/?mlat=${destLat}&mlon=${destLng}#map=16/${destLat}/${destLng}`;
                const gmapsHref =
                  startLat != null && startLng != null
                    ? `https://www.google.com/maps/dir/?api=1&origin=${startLat},${startLng}&destination=${destLat},${destLng}&travelmode=two-wheeler`
                    : `https://www.google.com/maps/dir/?api=1&destination=${destLat},${destLng}&travelmode=two-wheeler`;
                const targetLabel =
                  activeRide.status === "IN_PROGRESS" ? "Drop-off" : "Pickup";

                return (
                  <>
                    <a
                      href={gmapsHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-lg border border-brand-300 bg-brand-50 px-4 text-sm font-semibold text-brand-700 transition-colors hover:bg-brand-100"
                    >
                      <Navigation className="h-4 w-4" />
                      Navigate ({targetLabel})
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                    <a
                      href={osmHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-lg border border-surface-border bg-surface-primary px-4 text-sm font-medium text-text-primary transition-colors hover:bg-surface-secondary"
                    >
                      <MapPin className="h-4 w-4 text-brand-500" />
                      Open OSM Map
                    </a>
                  </>
                );
              })()}

              {activeRide.status === "CAPTAIN_ASSIGNED" && (
                <>
                  <Button
                    size="lg"
                    variant="secondary"
                    className="flex-1"
                    onClick={() =>
                      markArriving.mutate(
                        activeRide.ride_id || activeRide.request_id
                      )
                    }
                    isLoading={markArriving.isPending}
                  >
                    On the Way to Pickup
                  </Button>
                  <Button
                    size="lg"
                    className="flex-1"
                    onClick={() =>
                      markArrived.mutate(
                        activeRide.ride_id || activeRide.request_id
                      )
                    }
                    isLoading={markArrived.isPending}
                  >
                    Mark Arrived at Pickup
                  </Button>
                </>
              )}

              {activeRide.status === "CAPTAIN_ARRIVING" && (
                <Button
                  size="lg"
                  className="flex-1"
                  onClick={() =>
                    markArrived.mutate(
                      activeRide.ride_id || activeRide.request_id
                    )
                  }
                  isLoading={markArrived.isPending}
                >
                  Mark Arrived at Pickup
                </Button>
              )}

              {activeRide.status !== "IN_PROGRESS" &&
                activeRide.status !== "COMPLETED" && (
                  <Button
                    variant="outline"
                    size="lg"
                    className="border-red-200 text-status-error hover:bg-red-50"
                    onClick={() => setCancelOpen(true)}
                  >
                    Cancel Ride
                  </Button>
                )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Incoming Ride Offers Queue */}
      {!activeRide && isOnline && isApproved && offers.length > 0 && (
        <div className="space-y-4">
          {offers.map((offer, idx) => (
            <OfferCard
              key={offer.request_id}
              offer={offer}
              isPreviewed={
                selectedOfferId
                  ? selectedOfferId === offer.request_id
                  : idx === 0
              }
              onPreview={(id) => setSelectedOfferId(id)}
              accepting={
                acceptOffer.isPending &&
                acceptOffer.variables === offer.request_id
              }
              declining={
                declineOffer.isPending &&
                declineOffer.variables === offer.request_id
              }
              onAccept={(id) => acceptOffer.mutate(id)}
              onDecline={(id) => declineOffer.mutate(id)}
            />
          ))}
        </div>
      )}

      {/* Waiting State */}
      {!activeRide && (!isOnline || !isApproved || offers.length === 0) && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-center">
            <div
              className={cn(
                "mb-4 flex h-20 w-20 items-center justify-center rounded-full bg-brand-50 text-brand-500",
                isOnline && isApproved && "animate-pulse-soft"
              )}
            >
              <Bike className="h-10 w-10" />
            </div>
            <h2 className="text-xl font-bold text-text-primary">
              {!isApproved
                ? "Verification in progress"
                : isOnline
                ? "You're online and ready"
                : "You are currently offline"}
            </h2>
            <p className="mt-1.5 max-w-md text-sm text-text-secondary">
              {!isApproved
                ? profile?.kyc_complete
                  ? "Your KYC documents and declaration are submitted! Once an admin verifies and approves your account, you can go online."
                  : "Complete your Profile, Two-Wheeler details, Aadhaar Front & Back, and Licence / Declaration so an admin can approve your account."
                : isOnline
                ? `Listening for live ride requests in ${
                    profile?.city_name || "your city"
                  }. New offers matching your active vehicle category will appear automatically.`
                : "Toggle your duty switch above to go online and start receiving ride requests."}
            </p>
            {!isApproved && profile && (
              <div className="mt-4 flex flex-wrap justify-center gap-2.5">
                <Link href="/captain/profile">
                  <Button size="sm" variant="outline">
                    Profile &amp; Vehicle
                  </Button>
                </Link>
                <Link href="/captain/documents">
                  <Button size="sm">
                    {profile.kyc_complete
                      ? "View Submitted KYC"
                      : "Complete KYC & Declaration"}
                  </Button>
                </Link>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Cancel Ride Modal */}
      <Modal
        open={cancelOpen}
        onOpenChange={setCancelOpen}
        title="Cancel Assigned Ride"
        description="Are you sure you want to cancel this ride before pickup?"
      >
        <div className="space-y-4">
          <Input
            label="Reason (optional)"
            placeholder="Vehicle issue / Traffic block"
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button variant="outline" onClick={() => setCancelOpen(false)}>
              Keep Ride
            </Button>
            <Button
              variant="destructive"
              onClick={handleConfirmCancel}
              isLoading={cancelRide.isPending}
            >
              Confirm Cancel
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
