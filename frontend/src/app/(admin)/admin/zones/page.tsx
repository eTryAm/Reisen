"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Bike,
  CheckCircle2,
  Compass,
  Edit3,
  IndianRupee,
  MapPin,
  Navigation,
  PenTool,
  Plus,
  RefreshCw,
  Trash2,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import {
  MapPinPoint,
  ServiceZoneMap,
} from "@/components/maps/ServiceZoneMap";
import { extractZoneRing } from "@/components/maps/CityCenterHelper";
import {
  extractApiErrorMessage,
  useAdminCities,
  useCheckCoverage,
  useCreateZone,
  useDeleteZone,
  useUpdateZone,
  useUpdateZoneFarePolicy,
  useValidateTripGeography,
  useZoneCaptainAvailability,
  useZones,
} from "@/hooks/useAdmin";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import {
  CoverageCheckResult,
  ServiceZone,
  TripGeographyValidation,
  ZoneType,
} from "@/types";
import { cn } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

type WorkbenchMode = "browse" | "create" | "edit" | "tester";

function parseCoordinateInput(raw: string): number[][] | null {
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      if (
        parsed.length > 0 &&
        Array.isArray(parsed[0]) &&
        typeof parsed[0][0] === "number"
      ) {
        return parsed as number[][];
      }
      if (
        parsed.length > 0 &&
        Array.isArray(parsed[0]) &&
        Array.isArray(parsed[0][0])
      ) {
        return parsed[0] as number[][];
      }
    }
    if (
      parsed &&
      typeof parsed === "object" &&
      "coordinates" in parsed &&
      Array.isArray(parsed.coordinates?.[0])
    ) {
      return parsed.coordinates[0] as number[][];
    }
  } catch {
    return null;
  }
  return null;
}

function ZonesWorkbenchInner() {
  const searchParams = useSearchParams();
  const initialCityParam = searchParams.get("cityId") || "";
  const { selectedCityId, setSelectedCityId } = useAdminScopeStore();

  const citiesQuery = useAdminCities();
  const cities = React.useMemo(
    () => citiesQuery.data ?? [],
    [citiesQuery.data]
  );

  // Sync URL query param or default to first city
  React.useEffect(() => {
    if (initialCityParam) {
      setSelectedCityId(initialCityParam);
    }
  }, [initialCityParam, setSelectedCityId]);

  const effectiveCityId =
    selectedCityId || (cities.length > 0 ? cities[0].id : "");
  const activeCity = cities.find((c) => c.id === effectiveCityId) ?? null;

  const zonesQuery = useZones(effectiveCityId || undefined);
  const availabilityQuery = useZoneCaptainAvailability(
    effectiveCityId || undefined
  );

  const createZone = useCreateZone();
  const updateZone = useUpdateZone();
  const deleteZone = useDeleteZone();
  const updateZoneFare = useUpdateZoneFarePolicy();
  const checkCoverage = useCheckCoverage();
  const validateTrip = useValidateTripGeography();

  // Filters
  const [typeFilter, setTypeFilter] = React.useState<string>("all");
  const [statusFilter, setStatusFilter] = React.useState<string>("all");

  // Workbench mode
  const [mode, setMode] = React.useState<WorkbenchMode>("browse");
  const [selectedZoneId, setSelectedZoneId] = React.useState<string | null>(
    null
  );
  const [draftCoordinates, setDraftCoordinates] = React.useState<number[][]>(
    []
  );
  const [rawCoordsText, setRawCoordsText] = React.useState("");

  // Create / Edit form fields
  const [zoneName, setZoneName] = React.useState("");
  const [zoneSlug, setZoneSlug] = React.useState("");
  const [zoneType, setZoneType] = React.useState<ZoneType>("standard");
  const [zoneDesc, setZoneDesc] = React.useState("");
  const [allowsPickup, setAllowsPickup] = React.useState(true);
  const [allowsDropoff, setAllowsDropoff] = React.useState(true);
  const [zoneActive, setZoneActive] = React.useState(true);
  const [hoursStart, setHoursStart] = React.useState("");
  const [hoursEnd, setHoursEnd] = React.useState("");

  // Modals
  const [deleteTarget, setDeleteTarget] = React.useState<ServiceZone | null>(
    null
  );
  const [fareTarget, setFareTarget] = React.useState<ServiceZone | null>(null);
  const [fareName, setFareName] = React.useState("Zone Override Fare");
  const [baseFareInr, setBaseFareInr] = React.useState("20");
  const [perKmInr, setPerKmInr] = React.useState("8");
  const [minFareInr, setMinFareInr] = React.useState("25");
  const [waitingInr, setWaitingInr] = React.useState("1");
  const [cancelInr, setCancelInr] = React.useState("15");
  const [freeWaitMins, setFreeWaitMins] = React.useState("3");

  // PostGIS Tester state
  const [pinMode, setPinMode] = React.useState<
    "coverage" | "pickup" | "dropoff" | null
  >(null);
  const [coveragePin, setCoveragePin] = React.useState<MapPinPoint | null>(
    null
  );
  const [pickupPin, setPickupPin] = React.useState<MapPinPoint | null>(null);
  const [dropoffPin, setDropoffPin] = React.useState<MapPinPoint | null>(null);
  const [manualLat, setManualLat] = React.useState("12.9716");
  const [manualLng, setManualLng] = React.useState("77.5946");
  const [coverageResult, setCoverageResult] =
    React.useState<CoverageCheckResult | null>(null);
  const [tripResult, setTripResult] =
    React.useState<TripGeographyValidation | null>(null);

  const filteredZones = React.useMemo(() => {
    return (zonesQuery.data ?? []).filter((z) => {
      if (typeFilter !== "all" && z.zone_type !== typeFilter) return false;
      if (statusFilter === "active" && !z.is_active) return false;
      if (statusFilter === "inactive" && z.is_active) return false;
      return true;
    });
  }, [zonesQuery.data, typeFilter, statusFilter]);

  const selectedZone = React.useMemo(
    () =>
      (zonesQuery.data ?? []).find((z) => z.id === selectedZoneId) ?? null,
    [zonesQuery.data, selectedZoneId]
  );

  const startCreateWorkflow = () => {
    setMode("create");
    setPinMode(null);
    setSelectedZoneId(null);
    setZoneName("");
    setZoneSlug("");
    setZoneType("standard");
    setZoneDesc("");
    setAllowsPickup(true);
    setAllowsDropoff(true);
    setZoneActive(true);
    setHoursStart("");
    setHoursEnd("");
    setDraftCoordinates([]);
    setRawCoordsText("");
  };

  const startEditWorkflow = (zone: ServiceZone) => {
    setMode("edit");
    setPinMode(null);
    setSelectedZoneId(zone.id);
    setZoneName(zone.name);
    setZoneSlug(zone.slug);
    setZoneType(zone.zone_type);
    setZoneDesc(zone.description || "");
    setAllowsPickup(zone.allows_pickup);
    setAllowsDropoff(zone.allows_dropoff);
    setZoneActive(zone.is_active);
    setHoursStart(zone.operating_hours_start || "");
    setHoursEnd(zone.operating_hours_end || "");
    const ring = extractZoneRing(zone.coordinates, zone.geojson);
    setDraftCoordinates(ring);
    setRawCoordsText(ring.length > 0 ? JSON.stringify(ring) : "");
  };

  const handleDraftChange = (coords: number[][]) => {
    setDraftCoordinates(coords);
    setRawCoordsText(coords.length > 0 ? JSON.stringify(coords) : "");
  };

  const handleApplyRawCoords = () => {
    const parsed = parseCoordinateInput(rawCoordsText);
    if (!parsed || parsed.length < 3) {
      toast.error(
        "Invalid coordinates",
        "Provide at least 3 [lng, lat] pairs as JSON or GeoJSON Polygon."
      );
      return;
    }
    const clean =
      parsed.length >= 2 &&
      parsed[0][0] === parsed[parsed.length - 1][0] &&
      parsed[0][1] === parsed[parsed.length - 1][1]
        ? parsed.slice(0, -1)
        : parsed;
    setDraftCoordinates(clean);
    toast.success(`Loaded ${clean.length} polygon vertices onto map`);
  };

  const handleSaveZone = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveCityId) {
      toast.error("Select a city first");
      return;
    }
    if (draftCoordinates.length < 3) {
      toast.error(
        "Polygon boundary required",
        "Click at least 3 points on the map to form a zone boundary."
      );
      return;
    }

    const closed = [...draftCoordinates];
    const first = closed[0];
    const last = closed[closed.length - 1];
    if (first[0] !== last[0] || first[1] !== last[1]) {
      closed.push([first[0], first[1]]);
    }

    if (mode === "create") {
      const created = await createZone.mutateAsync({
        city_id: effectiveCityId,
        name: zoneName.trim(),
        slug: zoneSlug.trim().toLowerCase(),
        description: zoneDesc.trim() || null,
        zone_type: zoneType,
        allows_pickup: allowsPickup,
        allows_dropoff: allowsDropoff,
        is_active: zoneActive,
        operating_hours_start: hoursStart.trim() || null,
        operating_hours_end: hoursEnd.trim() || null,
        coordinates: closed,
      });
      setSelectedZoneId(created.id);
      setDraftCoordinates([]);
      setMode("browse");
    } else if (mode === "edit" && selectedZoneId) {
      await updateZone.mutateAsync({
        zoneId: selectedZoneId,
        payload: {
          name: zoneName.trim(),
          slug: zoneSlug.trim().toLowerCase(),
          description: zoneDesc.trim() || null,
          zone_type: zoneType,
          allows_pickup: allowsPickup,
          allows_dropoff: allowsDropoff,
          is_active: zoneActive,
          operating_hours_start: hoursStart.trim() || null,
          operating_hours_end: hoursEnd.trim() || null,
          coordinates: closed,
        },
      });
      setDraftCoordinates([]);
      setMode("browse");
    }
  };

  const handleMapPinClick = async (lat: number, lng: number) => {
    if (pinMode === "coverage") {
      setCoveragePin({ lat, lng, label: "Coverage Pin" });
      setManualLat(String(lat));
      setManualLng(String(lng));
      const res = await checkCoverage.mutateAsync({ lat, lng });
      setCoverageResult(res);
    } else if (pinMode === "pickup") {
      setPickupPin({ lat, lng, label: "Pickup" });
      setPinMode("dropoff");
      toast.info("Pickup pin placed", "Now click the map to place Drop-off pin.");
    } else if (pinMode === "dropoff") {
      setDropoffPin({ lat, lng, label: "Drop-off" });
      setPinMode(null);
      if (pickupPin) {
        const res = await validateTrip.mutateAsync({
          pickup_latitude: pickupPin.lat,
          pickup_longitude: pickupPin.lng,
          dropoff_latitude: lat,
          dropoff_longitude: lng,
        });
        setTripResult(res);
      }
    }
  };

  const handleManualCoverageTest = async () => {
    const lat = Number(manualLat);
    const lng = Number(manualLng);
    if (Number.isNaN(lat) || Number.isNaN(lng)) return;
    setCoveragePin({ lat, lng, label: "Coverage Pin" });
    const res = await checkCoverage.mutateAsync({ lat, lng });
    setCoverageResult(res);
  };

  const handleManualTripTest = async () => {
    if (!pickupPin || !dropoffPin) {
      toast.error("Place both Pickup and Drop-off pins on the map first.");
      return;
    }
    const res = await validateTrip.mutateAsync({
      pickup_latitude: pickupPin.lat,
      pickup_longitude: pickupPin.lng,
      dropoff_latitude: dropoffPin.lat,
      dropoff_longitude: dropoffPin.lng,
    });
    setTripResult(res);
  };

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Service Zone Workbench
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Draw PostGIS polygon boundaries, configure airport &amp; restricted
            zones, monitor captain density, and test spatial coverage.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            variant={mode === "tester" ? "primary" : "outline"}
            onClick={() => {
              setDraftCoordinates([]);
              setMode(mode === "tester" ? "browse" : "tester");
            }}
            leftIcon={<Compass className="h-4 w-4" />}
          >
            PostGIS Tester
          </Button>
          <Button
            onClick={startCreateWorkflow}
            disabled={!effectiveCityId}
            leftIcon={<Plus className="h-4 w-4" />}
          >
            Draw New Zone
          </Button>
        </div>
      </div>

      {/* Filter Bar */}
      <Card>
        <CardContent className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1">
            <label className="text-xs font-medium text-text-secondary">
              City
            </label>
            <select
              value={effectiveCityId}
              onChange={(e) => {
                setSelectedCityId(e.target.value);
                setSelectedZoneId(null);
                setDraftCoordinates([]);
                setMode("browse");
              }}
              aria-label="Select city for zones"
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm font-medium focus-ring"
            >
              {cities.length === 0 && <option value="">No cities loaded</option>}
              {cities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.state})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-text-secondary">
              Zone Type
            </label>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              aria-label="Filter by zone type"
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="all">All Types</option>
              <option value="standard">Standard</option>
              <option value="airport">Airport</option>
              <option value="restricted">Restricted</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-text-secondary">
              Status
            </label>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter by zone status"
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="all">All Statuses</option>
              <option value="active">Active Only</option>
              <option value="inactive">Inactive Only</option>
            </select>
          </div>

          <div className="flex items-end">
            <Button
              variant="outline"
              className="w-full"
              onClick={() => {
                zonesQuery.refetch();
                availabilityQuery.refetch();
              }}
              leftIcon={<RefreshCw className="h-4 w-4" />}
            >
              Refresh Zones &amp; Fleet
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Error State */}
      {(citiesQuery.isError || zonesQuery.isError) && (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 text-status-error" />
              <div>
                <p className="text-sm font-semibold text-text-primary">
                  Could not load geographic data
                </p>
                <p className="text-xs text-text-secondary">
                  {extractApiErrorMessage(
                    zonesQuery.error || citiesQuery.error
                  )}
                </p>
              </div>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                citiesQuery.refetch();
                zonesQuery.refetch();
              }}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Main Split Canvas: Map (7 cols) + Side Workbench Panel (5 cols) */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <ServiceZoneMap
            cityNameOrSlug={activeCity?.slug || activeCity?.name}
            zones={filteredZones}
            selectedZoneId={selectedZoneId}
            onSelectZone={(zone) => {
              setSelectedZoneId(zone.id);
            }}
            captainAvailability={availabilityQuery.data}
            drawMode={mode === "create" || mode === "edit"}
            draftCoordinates={draftCoordinates}
            onDraftChange={handleDraftChange}
            onFinishPolygon={(closed) => {
              setDraftCoordinates(extractZoneRing(closed, null));
              toast.success(
                `Polygon ready (${closed.length - 1} vertices)`,
                "Complete the zone form and click Save."
              );
            }}
            pinMode={mode === "tester" ? pinMode : null}
            onMapPinClick={handleMapPinClick}
            coveragePin={coveragePin}
            pickupPin={pickupPin}
            dropoffPin={dropoffPin}
            heightClassName="h-[540px]"
          />

          {/* Live Captain Availability Strip */}
          {availabilityQuery.data && availabilityQuery.data.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Bike className="h-4 w-4 text-brand-500" />
                  Live Captain Availability by Zone
                </CardTitle>
              </CardHeader>
              <CardContent className="grid gap-2.5 sm:grid-cols-2 md:grid-cols-3">
                {availabilityQuery.data.map((item) => (
                  <div
                    key={item.zone_id}
                    className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-secondary px-3.5 py-2.5 text-xs"
                  >
                    <span className="truncate font-semibold text-text-primary">
                      {item.zone_name}
                    </span>
                    <span className="shrink-0 font-mono text-text-secondary">
                      <strong className="text-status-success">
                        {item.available_captains}
                      </strong>
                      /{item.online_captains}
                    </span>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>

        {/* Right Workbench Panel */}
        <div className="space-y-4 lg:col-span-5">
          {/* MODE 1: Browse Zones List */}
          {mode === "browse" && (
            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-3">
                <CardTitle className="text-base">
                  Zones in {activeCity?.name || "City"} ({filteredZones.length})
                </CardTitle>
                <Button size="sm" onClick={startCreateWorkflow}>
                  <Plus className="h-3.5 w-3.5" />
                  New Zone
                </Button>
              </CardHeader>
              <CardContent className="space-y-3">
                {zonesQuery.isLoading ? (
                  <LoadingSpinner label="Loading zones..." />
                ) : filteredZones.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-surface-border p-8 text-center">
                    <MapPin className="mx-auto h-7 w-7 text-text-muted" />
                    <p className="mt-2 text-sm font-medium text-text-primary">
                      No service zones match your filters
                    </p>
                    <p className="mt-1 text-xs text-text-secondary">
                      Click &quot;Draw New Zone&quot; to draw a geofence on the
                      map.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2.5 max-h-[520px] overflow-y-auto pr-1">
                    {filteredZones.map((zone) => {
                      const avail = availabilityQuery.data?.find(
                        (a) => a.zone_id === zone.id
                      );
                      return (
                        <div
                          key={zone.id}
                          onClick={() => setSelectedZoneId(zone.id)}
                          className={cn(
                            "cursor-pointer rounded-xl border p-4 transition-colors",
                            zone.id === selectedZoneId
                              ? "border-brand-500 bg-brand-50/30"
                              : "border-surface-border hover:bg-surface-secondary/60"
                          )}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <div className="flex flex-wrap items-center gap-1.5">
                                <h3 className="text-sm font-bold text-text-primary">
                                  {zone.name}
                                </h3>
                                <Badge
                                  variant={
                                    zone.zone_type === "airport"
                                      ? "info"
                                      : zone.zone_type === "restricted"
                                      ? "error"
                                      : "brand"
                                  }
                                >
                                  {zone.zone_type}
                                </Badge>
                                <Badge
                                  variant={
                                    zone.is_active ? "success" : "default"
                                  }
                                >
                                  {zone.is_active ? "Active" : "Inactive"}
                                </Badge>
                              </div>
                              <p className="mt-1 text-xs text-text-secondary">
                                Pickup: {zone.allows_pickup ? "Allowed" : "No"}{" "}
                                • Dropoff:{" "}
                                {zone.allows_dropoff ? "Allowed" : "No"} •{" "}
                                {zone.operating_hours_start &&
                                zone.operating_hours_end
                                  ? `${zone.operating_hours_start}–${zone.operating_hours_end}`
                                  : "24/7"}
                              </p>
                              {avail && (
                                <p className="mt-1 text-xs font-medium text-status-success">
                                  {avail.available_captains} available /{" "}
                                  {avail.online_captains} online captains
                                </p>
                              )}
                            </div>

                            <div className="flex items-center gap-1">
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setFareTarget(zone);
                                }}
                                title="Zone fare override"
                              >
                                <IndianRupee className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  startEditWorkflow(zone);
                                }}
                                title="Edit zone & polygon"
                              >
                                <Edit3 className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setDeleteTarget(zone);
                                }}
                                title="Delete zone"
                              >
                                <Trash2 className="h-3.5 w-3.5 text-status-error" />
                              </Button>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {/* MODE 2: Create or Edit Zone Form */}
          {(mode === "create" || mode === "edit") && (
            <Card className="border-brand-300">
              <CardHeader className="flex flex-row items-center justify-between pb-3">
                <CardTitle className="flex items-center gap-2 text-base">
                  <PenTool className="h-4 w-4 text-brand-500" />
                  {mode === "create"
                    ? "Draw & Create Zone"
                    : `Edit Zone: ${selectedZone?.name || ""}`}
                </CardTitle>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setMode("browse");
                    setDraftCoordinates([]);
                  }}
                >
                  Cancel
                </Button>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSaveZone} className="space-y-3.5">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input
                      label="Zone Name"
                      placeholder="Indiranagar Core"
                      value={zoneName}
                      onChange={(e) => {
                        setZoneName(e.target.value);
                        if (mode === "create") {
                          setZoneSlug(
                            e.target.value
                              .toLowerCase()
                              .replace(/[^a-z0-9]+/g, "-")
                              .replace(/(^-|-$)/g, "")
                          );
                        }
                      }}
                      required
                    />
                    <Input
                      label="Slug"
                      placeholder="indiranagar-core"
                      value={zoneSlug}
                      onChange={(e) => setZoneSlug(e.target.value)}
                      required
                    />
                  </div>

                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="space-y-1.5">
                      <label className="block text-sm font-medium text-text-primary">
                        Zone Type
                      </label>
                      <select
                        value={zoneType}
                        onChange={(e) =>
                          setZoneType(e.target.value as ZoneType)
                        }
                        className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-2.5 text-sm focus-ring"
                      >
                        <option value="standard">Standard</option>
                        <option value="airport">Airport</option>
                        <option value="restricted">Restricted</option>
                      </select>
                    </div>
                    <Input
                      label="Hours Start"
                      type="time"
                      value={hoursStart}
                      onChange={(e) => setHoursStart(e.target.value)}
                    />
                    <Input
                      label="Hours End"
                      type="time"
                      value={hoursEnd}
                      onChange={(e) => setHoursEnd(e.target.value)}
                    />
                  </div>

                  <Input
                    label="Description"
                    placeholder="Operational notes for this geofence..."
                    value={zoneDesc}
                    onChange={(e) => setZoneDesc(e.target.value)}
                  />

                  <div className="flex flex-wrap gap-4 rounded-xl bg-surface-secondary p-3 text-xs font-medium">
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={zoneActive}
                        onChange={(e) => setZoneActive(e.target.checked)}
                        className="h-4 w-4 accent-brand-500"
                      />
                      Active
                    </label>
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={allowsPickup}
                        onChange={(e) => setAllowsPickup(e.target.checked)}
                        className="h-4 w-4 accent-brand-500"
                      />
                      Allows Pickup
                    </label>
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={allowsDropoff}
                        onChange={(e) => setAllowsDropoff(e.target.checked)}
                        className="h-4 w-4 accent-brand-500"
                      />
                      Allows Drop-off
                    </label>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-medium text-text-secondary">
                        Polygon Coordinates (JSON [[lng, lat], ...]) —{" "}
                        {draftCoordinates.length} vertices
                      </label>
                      <button
                        type="button"
                        onClick={handleApplyRawCoords}
                        className="text-xs font-semibold text-brand-600 hover:underline"
                      >
                        Load onto Map
                      </button>
                    </div>
                    <textarea
                      rows={3}
                      value={rawCoordsText}
                      onChange={(e) => setRawCoordsText(e.target.value)}
                      placeholder="Click on map to draw, or paste [[77.63,12.97],[77.65,12.97],[77.65,12.98]]"
                      className="w-full rounded-lg border border-surface-border px-3 py-2 font-mono text-xs focus-ring"
                    />
                  </div>

                  <div className="flex justify-end gap-2 pt-1">
                    {mode === "edit" && selectedZone && (
                      <>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => setFareTarget(selectedZone)}
                        >
                          Fare Override
                        </Button>
                        <Button
                          type="button"
                          variant="destructive"
                          size="sm"
                          onClick={() => setDeleteTarget(selectedZone)}
                        >
                          Delete
                        </Button>
                      </>
                    )}
                    <Button
                      type="submit"
                      isLoading={createZone.isPending || updateZone.isPending}
                    >
                      {mode === "create" ? "Save Zone" : "Update Zone"}
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          )}

          {/* MODE 3: PostGIS Geographic Validation Tester */}
          {mode === "tester" && (
            <Card className="border-slate-300">
              <CardHeader className="flex flex-row items-center justify-between pb-3">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Compass className="h-4 w-4 text-brand-500" />
                  PostGIS Geographic Validation Tester
                </CardTitle>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setMode("browse");
                    setPinMode(null);
                  }}
                >
                  Close
                </Button>
              </CardHeader>
              <CardContent className="space-y-5">
                {/* Single Point Coverage Check */}
                <div className="space-y-3 rounded-xl border border-surface-border p-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-bold text-text-primary">
                      1. Single Point Coverage (ST_Contains)
                    </h4>
                    <Button
                      size="sm"
                      variant={pinMode === "coverage" ? "primary" : "outline"}
                      onClick={() =>
                        setPinMode(pinMode === "coverage" ? null : "coverage")
                      }
                      leftIcon={<MapPin className="h-3.5 w-3.5" />}
                    >
                      {pinMode === "coverage" ? "Click Map..." : "Pick on Map"}
                    </Button>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      label="Latitude"
                      value={manualLat}
                      onChange={(e) => setManualLat(e.target.value)}
                    />
                    <Input
                      label="Longitude"
                      value={manualLng}
                      onChange={(e) => setManualLng(e.target.value)}
                    />
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    className="w-full"
                    onClick={handleManualCoverageTest}
                    isLoading={checkCoverage.isPending}
                  >
                    Check Coverage
                  </Button>

                  {coverageResult && (
                    <div
                      className={cn(
                        "rounded-lg border p-3 text-xs space-y-1",
                        coverageResult.covered
                          ? "border-green-200 bg-green-50 text-green-900"
                          : "border-amber-200 bg-amber-50 text-amber-900"
                      )}
                    >
                      <div className="flex items-center gap-1.5 font-bold">
                        {coverageResult.covered ? (
                          <CheckCircle2 className="h-4 w-4 text-status-success" />
                        ) : (
                          <XCircle className="h-4 w-4 text-status-error" />
                        )}
                        <span>
                          {coverageResult.covered
                            ? `Covered (${coverageResult.city?.name || "City"})`
                            : "Outside Active Coverage"}
                        </span>
                      </div>
                      {coverageResult.message && (
                        <p>{coverageResult.message}</p>
                      )}
                      {coverageResult.zones.length > 0 && (
                        <p>
                          Zones:{" "}
                          {coverageResult.zones.map((z) => z.name).join(", ")}
                        </p>
                      )}
                    </div>
                  )}
                </div>

                {/* Full Trip Geography Validation */}
                <div className="space-y-3 rounded-xl border border-surface-border p-4">
                  <h4 className="text-sm font-bold text-text-primary">
                    2. Full Trip Validation (Pickup → Drop-off)
                  </h4>
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      size="sm"
                      variant={pinMode === "pickup" ? "primary" : "outline"}
                      onClick={() => setPinMode("pickup")}
                      leftIcon={<Navigation className="h-3.5 w-3.5" />}
                    >
                      Drop Pickup Pin
                    </Button>
                    <Button
                      size="sm"
                      variant={pinMode === "dropoff" ? "primary" : "outline"}
                      onClick={() => setPinMode("dropoff")}
                      leftIcon={<MapPin className="h-3.5 w-3.5" />}
                    >
                      Drop Drop-off Pin
                    </Button>
                  </div>

                  <div className="text-xs text-text-secondary space-y-1">
                    <p>
                      Pickup:{" "}
                      {pickupPin
                        ? `${pickupPin.lat}, ${pickupPin.lng}`
                        : "Not set"}
                    </p>
                    <p>
                      Drop-off:{" "}
                      {dropoffPin
                        ? `${dropoffPin.lat}, ${dropoffPin.lng}`
                        : "Not set"}
                    </p>
                  </div>

                  <Button
                    size="sm"
                    className="w-full"
                    onClick={handleManualTripTest}
                    isLoading={validateTrip.isPending}
                  >
                    Validate Trip Geography
                  </Button>

                  {tripResult && (
                    <div
                      className={cn(
                        "rounded-lg border p-3 text-xs space-y-1",
                        tripResult.is_valid
                          ? "border-green-200 bg-green-50 text-green-900"
                          : "border-red-200 bg-red-50 text-red-900"
                      )}
                    >
                      <div className="flex items-center justify-between font-bold">
                        <span>
                          {tripResult.is_valid
                            ? "Trip Allowed"
                            : "Trip Blocked"}
                        </span>
                        <code className="rounded bg-white/70 px-1.5 py-0.5 font-mono text-[10px]">
                          {tripResult.reason_code}
                        </code>
                      </div>
                      <p>{tripResult.message}</p>
                      {tripResult.pickup_zone_name && (
                        <p>
                          Zones: {tripResult.pickup_zone_name} →{" "}
                          {tripResult.destination_zone_name}
                        </p>
                      )}
                      {typeof tripResult.straight_line_distance_km ===
                        "number" && (
                        <p>
                          Straight-line distance:{" "}
                          {tripResult.straight_line_distance_km.toFixed(2)} km
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Soft Delete Zone Confirmation Modal */}
      <Modal
        open={!!deleteTarget}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Delete Service Zone"
        description={`Soft-delete "${deleteTarget?.name}"?`}
      >
        <div className="space-y-4">
          <p className="text-sm text-text-secondary">
            Deleting this zone will remove it from active dispatch coverage.
            Historical ride records referencing this zone remain preserved.
          </p>
          <div className="flex justify-end gap-3">
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              isLoading={deleteZone.isPending}
              onClick={async () => {
                if (!deleteTarget) return;
                await deleteZone.mutateAsync(deleteTarget.id);
                setDeleteTarget(null);
                setSelectedZoneId(null);
                setMode("browse");
              }}
            >
              Confirm Delete
            </Button>
          </div>
        </div>
      </Modal>

      {/* Zone Fare Override Modal */}
      <Modal
        open={!!fareTarget}
        onOpenChange={(open) => !open && setFareTarget(null)}
        title={`Zone Fare Override: ${fareTarget?.name || ""}`}
        description="Configure zone-specific fare pricing (e.g. airport surcharge). All INR amounts convert to paise."
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!fareTarget) return;
            await updateZoneFare.mutateAsync({
              zoneId: fareTarget.id,
              payload: {
                name: fareName.trim() || `${fareTarget.name} Fare`,
                base_fare_paise: Math.round(Number(baseFareInr) * 100),
                per_km_fare_paise: Math.round(Number(perKmInr) * 100),
                minimum_fare_paise: Math.round(Number(minFareInr) * 100),
                waiting_charge_per_min_paise: Math.round(
                  Number(waitingInr) * 100
                ),
                cancellation_charge_paise: Math.round(Number(cancelInr) * 100),
                free_waiting_minutes: Math.round(Number(freeWaitMins)),
              },
            });
            setFareTarget(null);
          }}
          className="space-y-4"
        >
          <Input
            label="Policy Name"
            value={fareName}
            onChange={(e) => setFareName(e.target.value)}
            required
          />
          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label="Base Fare (₹)"
              type="number"
              step="0.5"
              value={baseFareInr}
              onChange={(e) => setBaseFareInr(e.target.value)}
            />
            <Input
              label="Per km (₹)"
              type="number"
              step="0.5"
              value={perKmInr}
              onChange={(e) => setPerKmInr(e.target.value)}
            />
            <Input
              label="Min Fare (₹)"
              type="number"
              step="0.5"
              value={minFareInr}
              onChange={(e) => setMinFareInr(e.target.value)}
            />
            <Input
              label="Wait / min (₹)"
              type="number"
              step="0.5"
              value={waitingInr}
              onChange={(e) => setWaitingInr(e.target.value)}
            />
            <Input
              label="Cancel Fee (₹)"
              type="number"
              step="0.5"
              value={cancelInr}
              onChange={(e) => setCancelInr(e.target.value)}
            />
            <Input
              label="Free Wait (min)"
              type="number"
              value={freeWaitMins}
              onChange={(e) => setFreeWaitMins(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setFareTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={updateZoneFare.isPending}>
              Save Zone Fare
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export default function AdminZonesPage() {
  return (
    <React.Suspense
      fallback={
        <div className="py-16">
          <LoadingSpinner label="Loading Service Zone Workbench..." />
        </div>
      }
    >
      <ZonesWorkbenchInner />
    </React.Suspense>
  );
}
