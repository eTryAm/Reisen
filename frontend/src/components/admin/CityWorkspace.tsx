"use client";

import * as React from "react";
import Link from "next/link";
import * as Tabs from "@radix-ui/react-tabs";
import * as Switch from "@radix-ui/react-switch";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  Edit3,
  IndianRupee,
  Lock,
  MapPin,
  Plus,
  RefreshCw,
  Settings,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
  X,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { ServiceZoneMap } from "@/components/maps/ServiceZoneMap";
import {
  extractApiErrorMessage,
  useActivateCity,
  useAssignCityAdmin,
  useAuthorizeCity,
  useAutoMetroZone,
  useCityAdmins,
  useCityCompliance,
  useCityPerformance,
  useCityPricing,
  useCitySettings,
  useCreateComplianceRecord,
  useDeactivateCity,
  useQuickApproveCompliance,
  useRevokeCityAdmin,
  useRevokeCityAuthorization,
  useUpdateCity,
  useUpdateCityCommissionPolicy,
  useUpdateCityFarePolicy,
  useUpdateCitySettings,
  useUpdateComplianceRecord,
  useUpdateZone,
  useZones,
} from "@/hooks/useAdmin";
import { useAdminVehicleCategories } from "@/hooks/useVehicleCategories";
import { City, ComplianceRecord } from "@/types";
import { cn, formatINR } from "@/lib/utils";

const COMPLIANCE_CATEGORY_LABELS: Record<string, string> = {
  aggregator_license: "Aggregator Licence",
  motorcycle_permit: "Motorcycle Permit",
  vehicle_eligibility: "Vehicle Eligibility",
  insurance_requirement: "Insurance",
  captain_eligibility: "Captain Eligibility",
  safety_requirement: "Safety",
  operational_restriction: "Operational Restrictions",
  other: "Other Compliance",
};

const LANGUAGE_OPTIONS = [
  { code: "en", label: "English (en)" },
  { code: "hi", label: "Hindi (hi)" },
  { code: "kn", label: "Kannada (kn)" },
  { code: "te", label: "Telugu (te)" },
  { code: "ta", label: "Tamil (ta)" },
  { code: "mr", label: "Marathi (mr)" },
];

interface CityWorkspaceProps {
  city: City;
  onClose: () => void;
}

export function CityWorkspace({ city, onClose }: CityWorkspaceProps) {
  const [activeTab, setActiveTab] = React.useState("overview");

  const [fareCategorySlug, setFareCategorySlug] = React.useState("bike");
  const categoriesQuery = useAdminVehicleCategories(city.id);

  // Queries
  const performanceQuery = useCityPerformance(city.id);
  const complianceQuery = useCityCompliance(city.id);
  const zonesQuery = useZones(city.id);
  const settingsQuery = useCitySettings(city.id);
  const pricingQuery = useCityPricing(city.id, fareCategorySlug);
  const adminsQuery = useCityAdmins(city.id);

  // Mutations
  const updateCity = useUpdateCity();
  const activateCity = useActivateCity();
  const deactivateCity = useDeactivateCity();
  const authorizeCity = useAuthorizeCity();
  const quickApproveCompliance = useQuickApproveCompliance();
  const autoMetroZone = useAutoMetroZone();
  const revokeAuthorization = useRevokeCityAuthorization();

  const createCompliance = useCreateComplianceRecord();
  const updateCompliance = useUpdateComplianceRecord();
  const updateZone = useUpdateZone();
  const updateSettings = useUpdateCitySettings();
  const updateFarePolicy = useUpdateCityFarePolicy();
  const updateCommissionPolicy = useUpdateCityCommissionPolicy();
  const assignCityAdmin = useAssignCityAdmin();
  const revokeCityAdmin = useRevokeCityAdmin();

  // Tab 1: Overview form state
  const [editName, setEditName] = React.useState(city.name);
  const [editState, setEditState] = React.useState(city.state);
  const [editTimezone, setEditTimezone] = React.useState(city.timezone || "Asia/Kolkata");
  const [editStart, setEditStart] = React.useState(city.operating_hours_start || "06:00");
  const [editEnd, setEditEnd] = React.useState(city.operating_hours_end || "23:00");

  React.useEffect(() => {
    setEditName(city.name);
    setEditState(city.state);
    setEditTimezone(city.timezone || "Asia/Kolkata");
    setEditStart(city.operating_hours_start || "06:00");
    setEditEnd(city.operating_hours_end || "23:00");
  }, [city]);

  // Tab 2: Compliance modals
  const [verifyTarget, setVerifyTarget] = React.useState<ComplianceRecord | null>(null);
  const [compIsCompliant, setCompIsCompliant] = React.useState(false);
  const [compDocRef, setCompDocRef] = React.useState("");
  const [compDocUrl, setCompDocUrl] = React.useState("");
  const [compApprovedAt, setCompApprovedAt] = React.useState("");
  const [compValidFrom, setCompValidFrom] = React.useState("");
  const [compValidUntil, setCompValidUntil] = React.useState("");
  const [compNotes, setCompNotes] = React.useState("");

  const [addCompOpen, setAddCompOpen] = React.useState(false);
  const [newCompType, setNewCompType] = React.useState("other");
  const [newCompTitle, setNewCompTitle] = React.useState("");
  const [newCompDesc, setNewCompDesc] = React.useState("");
  const [newCompRequired, setNewCompRequired] = React.useState(true);

  const openVerifyModal = (rec: ComplianceRecord) => {
    setVerifyTarget(rec);
    setCompIsCompliant(rec.is_compliant);
    setCompDocRef(rec.document_reference || "");
    setCompDocUrl(rec.document_url || "");
    setCompApprovedAt(rec.approved_at ? rec.approved_at.slice(0, 10) : "");
    setCompValidFrom(rec.valid_from ? rec.valid_from.slice(0, 10) : "");
    setCompValidUntil(rec.valid_until ? rec.valid_until.slice(0, 10) : "");
    setCompNotes(rec.notes || "");
  };

  const handleSaveCompliance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!verifyTarget) return;
    await updateCompliance.mutateAsync({
      cityId: city.id,
      recordId: verifyTarget.id,
      payload: {
        is_compliant: compIsCompliant,
        document_reference: compDocRef.trim() || null,
        document_url: compDocUrl.trim() || null,
        approved_at: compApprovedAt ? `${compApprovedAt}T00:00:00Z` : null,
        valid_from: compValidFrom ? `${compValidFrom}T00:00:00Z` : null,
        valid_until: compValidUntil ? `${compValidUntil}T23:59:59Z` : null,
        notes: compNotes.trim() || null,
      },
    });
    setVerifyTarget(null);
  };

  const handleCreateCustomCompliance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCompTitle.trim()) return;
    await createCompliance.mutateAsync({
      cityId: city.id,
      payload: {
        record_type: newCompType,
        title: newCompTitle.trim(),
        description: newCompDesc.trim() || null,
        is_required: newCompRequired,
      },
    });
    setAddCompOpen(false);
    setNewCompTitle("");
    setNewCompDesc("");
  };

  // Tab 4: Settings & Pricing forms
  const [defaultLang, setDefaultLang] = React.useState("en");
  const [supportedLangs, setSupportedLangs] = React.useState<string[]>(["en", "hi"]);
  const [searchRadiusKm, setSearchRadiusKm] = React.useState("5");
  const [minRideKm, setMinRideKm] = React.useState("0.5");
  const [maxRideKm, setMaxRideKm] = React.useState("50");
  const [expirySeconds, setExpirySeconds] = React.useState("30");
  const [maxAttempts, setMaxAttempts] = React.useState("5");
  const [allowInterZone, setAllowInterZone] = React.useState(true);

  React.useEffect(() => {
    const s = settingsQuery.data;
    if (!s) return;
    setDefaultLang(s.default_language || "en");
    setSupportedLangs(s.supported_languages || ["en", "hi"]);
    setSearchRadiusKm(String(s.captain_search_radius_km ?? 5));
    setMinRideKm(String(s.min_ride_distance_km ?? 0.5));
    setMaxRideKm(String(s.max_ride_distance_km ?? 50));
    setExpirySeconds(String(s.request_expiry_seconds ?? 30));
    setMaxAttempts(String(s.max_assignment_attempts ?? 5));
    setAllowInterZone(s.allow_inter_zone_rides ?? true);
  }, [settingsQuery.data]);

  const [fareName, setFareName] = React.useState("Standard Bike Fare");
  const [baseFareInr, setBaseFareInr] = React.useState("15");
  const [perKmInr, setPerKmInr] = React.useState("7");
  const [perMinInr, setPerMinInr] = React.useState("0");
  const [bookingFeeInr, setBookingFeeInr] = React.useState("0");
  const [minFareInr, setMinFareInr] = React.useState("20");
  const [minDistanceKm, setMinDistanceKm] = React.useState("0");
  const [waitingInr, setWaitingInr] = React.useState("1");
  const [cancelInr, setCancelInr] = React.useState("15");
  const [freeWaitMins, setFreeWaitMins] = React.useState("3");
  const [surgeMultiplier, setSurgeMultiplier] = React.useState("1");

  const [commPercent, setCommPercent] = React.useState("15");
  const [minCommInr, setMinCommInr] = React.useState("3");

  React.useEffect(() => {
    const f = pricingQuery.data?.active_fare_config;
    const catMeta = (categoriesQuery.data ?? []).find(
      (cat) => cat.slug === fareCategorySlug
    );
    const catDefaults = catMeta?.fare_defaults;
    if (f) {
      setFareName(f.name || `Standard ${catMeta?.display_name || "Bike"} Fare`);
      setBaseFareInr(String((f.base_fare_paise / 100).toFixed(2)));
      setPerKmInr(String((f.per_km_fare_paise / 100).toFixed(2)));
      setPerMinInr(String(((f.per_minute_fare_paise ?? 0) / 100).toFixed(2)));
      setBookingFeeInr(String(((f.booking_fee_paise ?? 0) / 100).toFixed(2)));
      setMinFareInr(String((f.minimum_fare_paise / 100).toFixed(2)));
      setMinDistanceKm(String(f.min_distance_km ?? 0));
      setWaitingInr(String((f.waiting_charge_per_min_paise / 100).toFixed(2)));
      setCancelInr(String((f.cancellation_charge_paise / 100).toFixed(2)));
      setFreeWaitMins(String(f.free_waiting_minutes ?? 3));
      setSurgeMultiplier(String(f.surge_multiplier ?? 1));
    } else if (catDefaults) {
      setFareName(
        catDefaults.name || `Standard ${catMeta?.display_name || "Vehicle"} Fare`
      );
      setBaseFareInr(
        String((((catDefaults.base_fare_paise ?? 1500) as number) / 100).toFixed(2))
      );
      setPerKmInr(
        String((((catDefaults.per_km_fare_paise ?? 700) as number) / 100).toFixed(2))
      );
      setPerMinInr(
        String((((catDefaults.per_minute_fare_paise ?? 0) as number) / 100).toFixed(2))
      );
      setBookingFeeInr(
        String((((catDefaults.booking_fee_paise ?? 0) as number) / 100).toFixed(2))
      );
      setMinFareInr(
        String((((catDefaults.minimum_fare_paise ?? 2000) as number) / 100).toFixed(2))
      );
      setMinDistanceKm(String(catDefaults.min_distance_km ?? 0));
      setWaitingInr(
        String(
          (((catDefaults.waiting_charge_per_min_paise ?? 100) as number) / 100).toFixed(2)
        )
      );
      setCancelInr(
        String(
          (((catDefaults.cancellation_charge_paise ?? 1500) as number) / 100).toFixed(2)
        )
      );
      setFreeWaitMins(String(catDefaults.free_waiting_minutes ?? 3));
      setSurgeMultiplier(String(catDefaults.surge_multiplier ?? 1));
    }
    const c = pricingQuery.data?.active_commission_config;
    if (c) {
      setCommPercent(String(c.commission_rate_percent ?? 15));
      setMinCommInr(String((c.minimum_commission_paise / 100).toFixed(2)));
    }
  }, [pricingQuery.data, fareCategorySlug, categoriesQuery.data]);

  // Tab 5: City Admins form
  const [adminEmail, setAdminEmail] = React.useState("");
  const [adminRole, setAdminRole] = React.useState("City Admin");

  const toggleLanguage = (code: string) => {
    setSupportedLangs((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  // Determine authorization blockers from compliance records
  const records = complianceQuery.data ?? [];
  const blockingRecords = records.filter((r) => {
    if (!r.is_required) return false;
    if (!r.is_compliant) return true;
    if (r.valid_until && new Date(r.valid_until).getTime() <= Date.now()) {
      return true;
    }
    return false;
  });

  const summary = city.compliance_summary;
  const readyForAuth =
    records.length > 0
      ? blockingRecords.length === 0
      : Boolean(summary?.ready_for_authorization);

  return (
    <Card className="border-2 border-brand-200 shadow-hover">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-4 border-b border-surface-border bg-surface-secondary/50 pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="text-xl font-bold text-text-primary">
              {city.name}, {city.state}
            </CardTitle>
            <Badge variant={city.is_active ? "success" : "default"}>
              {city.is_active ? "Active" : "Inactive"}
            </Badge>
            <Badge
              variant={city.is_operationally_authorized ? "info" : "warning"}
            >
              {city.is_operationally_authorized
                ? "Authorized"
                : "Pending Authorization"}
            </Badge>
          </div>
          <p className="text-xs text-text-secondary">
            Slug: <code className="font-mono">{city.slug}</code> • Timezone:{" "}
            {city.timezone} • Hours:{" "}
            {city.operating_hours_start && city.operating_hours_end
              ? `${city.operating_hours_start} – ${city.operating_hours_end}`
              : "24/7"}
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close city workspace"
          className="rounded-lg p-2 text-text-muted hover:bg-surface-tertiary hover:text-text-primary"
        >
          <X className="h-5 w-5" />
        </button>
      </CardHeader>

      <CardContent className="p-0">
        <Tabs.Root value={activeTab} onValueChange={setActiveTab}>
          <Tabs.List className="flex overflow-x-auto border-b border-surface-border bg-surface-primary px-4">
            {[
              { id: "overview", label: "Overview & Authorization", icon: ShieldCheck },
              { id: "compliance", label: "Compliance Checklist", icon: ClipboardCheck },
              { id: "zones", label: "Service Zones", icon: MapPin },
              { id: "settings", label: "Settings & Pricing", icon: Settings },
              { id: "admins", label: "City Admins", icon: Users },
            ].map((tab) => {
              const Icon = tab.icon;
              return (
                <Tabs.Trigger
                  key={tab.id}
                  value={tab.id}
                  className={cn(
                    "inline-flex shrink-0 items-center gap-2 border-b-2 px-4 py-3.5 text-sm font-medium transition-colors",
                    activeTab === tab.id
                      ? "border-brand-500 text-brand-600"
                      : "border-transparent text-text-secondary hover:text-text-primary"
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {tab.label}
                </Tabs.Trigger>
              );
            })}
          </Tabs.List>

          {/* TAB 1: Overview & Authorization */}
          <Tabs.Content value="overview" className="p-6 space-y-6">
            {/* Operational Authorization Gate Panel */}
            <div
              className={cn(
                "rounded-xl border p-5 space-y-4",
                city.is_operationally_authorized
                  ? "border-green-200 bg-green-50/50"
                  : readyForAuth
                  ? "border-brand-200 bg-brand-50/40"
                  : "border-amber-200 bg-amber-50/60"
              )}
            >
              <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    {city.is_operationally_authorized ? (
                      <ShieldCheck className="h-5 w-5 text-status-success" />
                    ) : (
                      <Lock className="h-5 w-5 text-amber-700" />
                    )}
                    <h3 className="text-base font-bold text-text-primary">
                      Operational Authorization Gate
                    </h3>
                  </div>
                  <p className="text-sm text-text-secondary">
                    {city.is_operationally_authorized
                      ? "All required compliance records are verified. This city is authorized for bike ride operations."
                      : readyForAuth
                      ? "All required compliance checks passed! You can authorize operations now."
                      : "Authorization is blocked until all required compliance checks are marked compliant and non-expired."}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2.5 shrink-0">
                  {!city.is_operationally_authorized ? (
                    <Button
                      onClick={() =>
                        authorizeCity.mutate({ cityId: city.id, activate: true })
                      }
                      isLoading={authorizeCity.isPending}
                      leftIcon={<ShieldCheck className="h-4 w-4" />}
                    >
                      Authorize Operations
                    </Button>
                  ) : (
                    <>
                      <Button
                        variant={city.is_active ? "outline" : "primary"}
                        onClick={() =>
                          city.is_active
                            ? deactivateCity.mutate(city.id)
                            : activateCity.mutate(city.id)
                        }
                        isLoading={
                          activateCity.isPending || deactivateCity.isPending
                        }
                      >
                        {city.is_active ? "Pause City" : "Activate City"}
                      </Button>
                      <Button
                        variant="destructive"
                        onClick={() => revokeAuthorization.mutate(city.id)}
                        isLoading={revokeAuthorization.isPending}
                      >
                        Revoke Authorization
                      </Button>
                    </>
                  )}
                </div>
              </div>

              {!city.is_operationally_authorized && blockingRecords.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-white/90 p-3.5 text-xs">
                  <p className="mb-2 font-semibold text-amber-900">
                    Blocking Compliance Items ({blockingRecords.length}):
                  </p>
                  <ul className="grid gap-1.5 sm:grid-cols-2">
                    {blockingRecords.map((rec) => {
                      const expired =
                        rec.valid_until &&
                        new Date(rec.valid_until).getTime() <= Date.now();
                      return (
                        <li
                          key={rec.id}
                          className="flex items-center gap-1.5 text-amber-800"
                        >
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                          <span>
                            {rec.title} ({expired ? "Expired" : "Not verified"})
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </div>

            {/* City Performance KPIs */}
            <div className="space-y-2">
              <h4 className="text-sm font-semibold text-text-primary">
                City Performance KPIs
              </h4>
              {performanceQuery.isLoading ? (
                <div className="grid gap-3 sm:grid-cols-4">
                  {[1, 2, 3, 4].map((i) => (
                    <div
                      key={i}
                      className="h-20 animate-pulse rounded-xl bg-surface-tertiary"
                    />
                  ))}
                </div>
              ) : performanceQuery.isError ? (
                <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-800">
                  <span>
                    {extractApiErrorMessage(
                      performanceQuery.error,
                      "Unable to load city performance KPIs."
                    )}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => performanceQuery.refetch()}
                  >
                    Retry
                  </Button>
                </div>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                    <p className="text-xs text-text-secondary">Active Zones</p>
                    <p className="mt-1 text-xl font-bold text-text-primary">
                      {performanceQuery.data?.active_zones ?? 0} /{" "}
                      {performanceQuery.data?.total_zones ?? 0}
                    </p>
                  </div>
                  <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                    <p className="text-xs text-text-secondary">
                      Captains (Online / Approved)
                    </p>
                    <p className="mt-1 text-xl font-bold text-text-primary">
                      {performanceQuery.data?.online_captains ?? 0} /{" "}
                      {performanceQuery.data?.approved_captains ?? 0}
                    </p>
                  </div>
                  <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                    <p className="text-xs text-text-secondary">
                      Rides (Completed / Total)
                    </p>
                    <p className="mt-1 text-xl font-bold text-text-primary">
                      {performanceQuery.data?.completed_rides ?? 0} /{" "}
                      {performanceQuery.data?.total_rides ?? 0}
                    </p>
                  </div>
                  <div className="rounded-xl border border-surface-border bg-surface-secondary p-4">
                    <p className="text-xs text-text-secondary">Total Revenue</p>
                    <p className="mt-1 text-xl font-bold text-brand-600">
                      {formatINR(performanceQuery.data?.total_revenue_paise ?? 0)}
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* City Details Edit Form */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                updateCity.mutate({
                  cityId: city.id,
                  payload: {
                    name: editName.trim(),
                    state: editState.trim(),
                    timezone: editTimezone.trim(),
                    operating_hours_start: editStart.trim() || null,
                    operating_hours_end: editEnd.trim() || null,
                  },
                });
              }}
              className="space-y-4 rounded-xl border border-surface-border p-5"
            >
              <h4 className="text-sm font-semibold text-text-primary">
                City Metadata &amp; Operating Hours
              </h4>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Input
                  label="City Name"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  required
                />
                <Input
                  label="State"
                  value={editState}
                  onChange={(e) => setEditState(e.target.value)}
                  required
                />
                <Input
                  label="Timezone"
                  value={editTimezone}
                  onChange={(e) => setEditTimezone(e.target.value)}
                  required
                />
                <Input
                  label="Operating Hours Start"
                  type="time"
                  value={editStart}
                  onChange={(e) => setEditStart(e.target.value)}
                />
                <Input
                  label="Operating Hours End"
                  type="time"
                  value={editEnd}
                  onChange={(e) => setEditEnd(e.target.value)}
                />
              </div>
              <div className="flex justify-end">
                <Button type="submit" isLoading={updateCity.isPending}>
                  Save City Details
                </Button>
              </div>
            </form>
          </Tabs.Content>

          {/* TAB 2: Compliance Checklist */}
          <Tabs.Content value="compliance" className="p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-text-primary">
                  Regulatory &amp; Safety Compliance Checklist
                </h3>
                <p className="text-xs text-text-secondary">
                  All 7 required categories must be verified and within validity
                  dates before operational authorization.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {!city.is_operationally_authorized && (
                  <Button
                    size="sm"
                    onClick={() => quickApproveCompliance.mutate(city.id)}
                    isLoading={quickApproveCompliance.isPending}
                    leftIcon={<ShieldCheck className="h-4 w-4" />}
                  >
                    Quick Approve &amp; Activate
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setAddCompOpen(true)}
                  leftIcon={<Plus className="h-4 w-4" />}
                >
                  Add Custom Check
                </Button>
              </div>
            </div>

            {complianceQuery.isLoading ? (
              <LoadingSpinner label="Loading compliance records..." />
            ) : complianceQuery.isError ? (
              <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <span>{extractApiErrorMessage(complianceQuery.error)}</span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => complianceQuery.refetch()}
                >
                  Retry
                </Button>
              </div>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {records.map((rec) => {
                  const isExpired =
                    rec.valid_until &&
                    new Date(rec.valid_until).getTime() <= Date.now();
                  return (
                    <div
                      key={rec.id}
                      className={cn(
                        "flex flex-col justify-between gap-3 rounded-xl border p-4",
                        rec.is_compliant && !isExpired
                          ? "border-green-200 bg-green-50/30"
                          : "border-surface-border bg-surface-primary"
                      )}
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <span className="text-[11px] font-semibold uppercase tracking-wider text-brand-600">
                              {COMPLIANCE_CATEGORY_LABELS[rec.record_type] ||
                                rec.record_type}
                            </span>
                            <h4 className="text-sm font-semibold text-text-primary">
                              {rec.title}
                            </h4>
                          </div>
                          {rec.is_compliant && !isExpired ? (
                            <Badge variant="success">
                              <CheckCircle2 className="h-3 w-3" />
                              Compliant
                            </Badge>
                          ) : isExpired ? (
                            <Badge variant="error">
                              <XCircle className="h-3 w-3" />
                              Expired
                            </Badge>
                          ) : (
                            <Badge variant="warning">Pending</Badge>
                          )}
                        </div>
                        {rec.description && (
                          <p className="text-xs text-text-secondary">
                            {rec.description}
                          </p>
                        )}
                        <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1 text-[11px] text-text-muted">
                          <span>
                            Required: {rec.is_required ? "Yes" : "Optional"}
                          </span>
                          {rec.document_reference && (
                            <span>Ref: {rec.document_reference}</span>
                          )}
                          {rec.valid_until && (
                            <span>
                              Valid until:{" "}
                              {new Date(rec.valid_until).toLocaleDateString()}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex justify-end border-t border-surface-border pt-2.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => openVerifyModal(rec)}
                          leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                        >
                          Verify / Update
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Tabs.Content>

          {/* TAB 3: Service Zones */}
          <Tabs.Content value="zones" className="p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-text-primary">
                  City Service Zones ({zonesQuery.data?.length ?? 0})
                </h3>
                <p className="text-xs text-text-secondary">
                  Preview PostGIS geofenced zones or open the full map workbench
                  to draw and reshape boundaries.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {(zonesQuery.data?.length ?? 0) === 0 && (
                  <Button
                    size="sm"
                    onClick={() =>
                      autoMetroZone.mutate({ cityId: city.id, radiusKm: 35 })
                    }
                    isLoading={autoMetroZone.isPending}
                    leftIcon={<MapPin className="h-3.5 w-3.5" />}
                  >
                    Auto-Create Metro Zone (35 km)
                  </Button>
                )}
                <Link
                  href={`/admin/zones?cityId=${city.id}`}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-600"
                >
                  Open Zone Workbench
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>

            {zonesQuery.isLoading ? (
              <LoadingSpinner label="Loading service zones..." />
            ) : zonesQuery.isError ? (
              <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <span>{extractApiErrorMessage(zonesQuery.error)}</span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => zonesQuery.refetch()}
                >
                  Retry
                </Button>
              </div>
            ) : (
              <>
                <ServiceZoneMap
                  cityNameOrSlug={city.slug || city.name}
                  zones={zonesQuery.data ?? []}
                  heightClassName="h-[340px]"
                />

                <div className="overflow-x-auto rounded-xl border border-surface-border">
                  <table className="w-full text-left text-xs sm:text-sm">
                    <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                      <tr>
                        <th className="px-4 py-3 font-semibold">Zone</th>
                        <th className="px-4 py-3 font-semibold">Type</th>
                        <th className="px-4 py-3 font-semibold">Active</th>
                        <th className="px-4 py-3 font-semibold">Pickup</th>
                        <th className="px-4 py-3 font-semibold">Dropoff</th>
                        <th className="px-4 py-3 font-semibold">Hours</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {(zonesQuery.data ?? []).map((zone) => (
                        <tr key={zone.id}>
                          <td className="px-4 py-3 font-medium text-text-primary">
                            {zone.name}
                          </td>
                          <td className="px-4 py-3 capitalize">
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
                          </td>
                          <td className="px-4 py-3">
                            <Switch.Root
                              checked={zone.is_active}
                              onCheckedChange={(checked) =>
                                updateZone.mutate({
                                  zoneId: zone.id,
                                  payload: { is_active: checked },
                                })
                              }
                              aria-label={`Toggle ${zone.name} active`}
                              className={cn(
                                "relative h-5 w-9 cursor-pointer rounded-full transition-colors",
                                zone.is_active
                                  ? "bg-status-success"
                                  : "bg-slate-300"
                              )}
                            >
                              <Switch.Thumb
                                className={cn(
                                  "block h-3.5 w-3.5 rounded-full bg-white transition-transform",
                                  zone.is_active
                                    ? "translate-x-5"
                                    : "translate-x-1"
                                )}
                              />
                            </Switch.Root>
                          </td>
                          <td className="px-4 py-3">
                            <input
                              type="checkbox"
                              checked={zone.allows_pickup}
                              onChange={(e) =>
                                updateZone.mutate({
                                  zoneId: zone.id,
                                  payload: { allows_pickup: e.target.checked },
                                })
                              }
                              aria-label={`${zone.name} allows pickup`}
                              className="h-4 w-4 accent-brand-500"
                            />
                          </td>
                          <td className="px-4 py-3">
                            <input
                              type="checkbox"
                              checked={zone.allows_dropoff}
                              onChange={(e) =>
                                updateZone.mutate({
                                  zoneId: zone.id,
                                  payload: { allows_dropoff: e.target.checked },
                                })
                              }
                              aria-label={`${zone.name} allows dropoff`}
                              className="h-4 w-4 accent-brand-500"
                            />
                          </td>
                          <td className="px-4 py-3 text-text-secondary">
                            {zone.operating_hours_start &&
                            zone.operating_hours_end
                              ? `${zone.operating_hours_start} – ${zone.operating_hours_end}`
                              : "24/7"}
                          </td>
                        </tr>
                      ))}
                      {(zonesQuery.data ?? []).length === 0 && (
                        <tr>
                          <td
                            colSpan={6}
                            className="px-4 py-8 text-center text-sm text-text-muted"
                          >
                            No zones configured yet for {city.name}. Use the
                            Zone Workbench to draw one.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </Tabs.Content>

          {/* TAB 4: Settings & Pricing */}
          <Tabs.Content value="settings" className="p-6 space-y-6">
            {settingsQuery.isError || pricingQuery.isError ? (
              <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <span>
                  {extractApiErrorMessage(
                    settingsQuery.error || pricingQuery.error
                  )}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    settingsQuery.refetch();
                    pricingQuery.refetch();
                  }}
                >
                  Retry
                </Button>
              </div>
            ) : (
              <div className="grid gap-6 lg:grid-cols-2">
                {/* CitySettings Form */}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    updateSettings.mutate({
                      cityId: city.id,
                      payload: {
                        default_language: defaultLang,
                        supported_languages:
                          supportedLangs.length > 0 ? supportedLangs : ["en"],
                        captain_search_radius_km: Number(searchRadiusKm),
                        min_ride_distance_km: Number(minRideKm),
                        max_ride_distance_km: Number(maxRideKm),
                        request_expiry_seconds: Number(expirySeconds),
                        max_assignment_attempts: Number(maxAttempts),
                        allow_inter_zone_rides: allowInterZone,
                      },
                    });
                  }}
                  className="space-y-4 rounded-xl border border-surface-border p-5"
                >
                  <h4 className="text-base font-bold text-text-primary">
                    Dispatch &amp; Localization Settings
                  </h4>

                  <div className="space-y-1.5">
                    <label className="block text-sm font-medium text-text-primary">
                      Default Language
                    </label>
                    <select
                      value={defaultLang}
                      onChange={(e) => setDefaultLang(e.target.value)}
                      className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                    >
                      {LANGUAGE_OPTIONS.map((lang) => (
                        <option key={lang.code} value={lang.code}>
                          {lang.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-2">
                    <span className="block text-sm font-medium text-text-primary">
                      Supported Languages
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {LANGUAGE_OPTIONS.map((lang) => {
                        const checked = supportedLangs.includes(lang.code);
                        return (
                          <button
                            key={lang.code}
                            type="button"
                            onClick={() => toggleLanguage(lang.code)}
                            className={cn(
                              "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                              checked
                                ? "border-brand-500 bg-brand-50 text-brand-700"
                                : "border-surface-border bg-white text-text-secondary"
                            )}
                          >
                            {lang.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input
                      label="Search Radius (km)"
                      type="number"
                      step="0.5"
                      value={searchRadiusKm}
                      onChange={(e) => setSearchRadiusKm(e.target.value)}
                    />
                    <Input
                      label="Request Expiry (sec)"
                      type="number"
                      value={expirySeconds}
                      onChange={(e) => setExpirySeconds(e.target.value)}
                    />
                    <Input
                      label="Min Ride Distance (km)"
                      type="number"
                      step="0.1"
                      value={minRideKm}
                      onChange={(e) => setMinRideKm(e.target.value)}
                    />
                    <Input
                      label="Max Ride Distance (km)"
                      type="number"
                      step="1"
                      value={maxRideKm}
                      onChange={(e) => setMaxRideKm(e.target.value)}
                    />
                    <Input
                      label="Max Assignment Attempts"
                      type="number"
                      value={maxAttempts}
                      onChange={(e) => setMaxAttempts(e.target.value)}
                    />
                  </div>

                  <label className="flex items-center gap-2.5 text-sm font-medium text-text-primary">
                    <input
                      type="checkbox"
                      checked={allowInterZone}
                      onChange={(e) => setAllowInterZone(e.target.checked)}
                      className="h-4 w-4 accent-brand-500"
                    />
                    Allow Inter-Zone Rides within {city.name}
                  </label>

                  <Button type="submit" isLoading={updateSettings.isPending}>
                    Save Settings
                  </Button>
                </form>

                {/* Fare & Commission Policies */}
                <div className="space-y-6">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const chosenCat = (categoriesQuery.data ?? []).find(
                        (cat) => cat.slug === fareCategorySlug
                      );
                      updateFarePolicy.mutate({
                        cityId: city.id,
                        payload: {
                          vehicle_category_id: chosenCat?.id ?? null,
                          vehicle_category_slug: fareCategorySlug,
                          name:
                            fareName.trim() ||
                            `Standard ${chosenCat?.display_name || "Bike"} Fare`,
                          base_fare_paise: Math.round(Number(baseFareInr) * 100),
                          per_km_fare_paise: Math.round(Number(perKmInr) * 100),
                          per_minute_fare_paise: Math.round(
                            Number(perMinInr || 0) * 100
                          ),
                          booking_fee_paise: Math.round(
                            Number(bookingFeeInr || 0) * 100
                          ),
                          minimum_fare_paise: Math.round(
                            Number(minFareInr) * 100
                          ),
                          min_distance_km: Number(minDistanceKm || 0),
                          waiting_charge_per_min_paise: Math.round(
                            Number(waitingInr) * 100
                          ),
                          cancellation_charge_paise: Math.round(
                            Number(cancelInr) * 100
                          ),
                          free_waiting_minutes: Math.round(Number(freeWaitMins)),
                          surge_multiplier: Math.max(
                            1,
                            Number(surgeMultiplier || 1)
                          ),
                        },
                      });
                    }}
                    className="space-y-4 rounded-xl border border-surface-border p-5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <IndianRupee className="h-4 w-4 text-brand-500" />
                        <h4 className="text-base font-bold text-text-primary">
                          City Fare Policy (INR)
                        </h4>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {(categoriesQuery.data ?? []).map((cat) => (
                          <button
                            key={cat.id}
                            type="button"
                            onClick={() => setFareCategorySlug(cat.slug)}
                            className={cn(
                              "rounded-full border px-2.5 py-1 text-xs font-semibold transition-colors",
                              fareCategorySlug === cat.slug
                                ? "border-brand-500 bg-brand-500 text-white"
                                : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
                            )}
                          >
                            {cat.display_name}
                          </button>
                        ))}
                      </div>
                    </div>
                    <Input
                      label="Policy Name"
                      value={fareName}
                      onChange={(e) => setFareName(e.target.value)}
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
                        label="Per min (₹)"
                        type="number"
                        step="0.25"
                        value={perMinInr}
                        onChange={(e) => setPerMinInr(e.target.value)}
                      />
                      <Input
                        label="Booking Fee (₹)"
                        type="number"
                        step="0.5"
                        value={bookingFeeInr}
                        onChange={(e) => setBookingFeeInr(e.target.value)}
                      />
                      <Input
                        label="Min Dist (km)"
                        type="number"
                        step="0.1"
                        value={minDistanceKm}
                        onChange={(e) => setMinDistanceKm(e.target.value)}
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
                      <Input
                        label="Surge Multiplier"
                        type="number"
                        step="0.1"
                        min={1}
                        max={5}
                        value={surgeMultiplier}
                        onChange={(e) => setSurgeMultiplier(e.target.value)}
                      />
                    </div>
                    <Button type="submit" isLoading={updateFarePolicy.isPending}>
                      Save{" "}
                      {fareCategorySlug === "e_rickshaw"
                        ? "E-Rickshaw"
                        : fareCategorySlug.toUpperCase()}{" "}
                      Fare Policy
                    </Button>
                  </form>

                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      updateCommissionPolicy.mutate({
                        cityId: city.id,
                        payload: {
                          commission_rate_percent: Number(commPercent),
                          minimum_commission_paise: Math.round(
                            Number(minCommInr) * 100
                          ),
                        },
                      });
                    }}
                    className="space-y-4 rounded-xl border border-surface-border p-5"
                  >
                    <h4 className="text-base font-bold text-text-primary">
                      Commission Policy
                    </h4>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <Input
                        label="Platform Commission (%)"
                        type="number"
                        step="0.5"
                        value={commPercent}
                        onChange={(e) => setCommPercent(e.target.value)}
                      />
                      <Input
                        label="Minimum Commission (₹)"
                        type="number"
                        step="0.5"
                        value={minCommInr}
                        onChange={(e) => setMinCommInr(e.target.value)}
                      />
                    </div>
                    <Button
                      type="submit"
                      variant="secondary"
                      isLoading={updateCommissionPolicy.isPending}
                    >
                      Save Commission Policy
                    </Button>
                  </form>
                </div>
              </div>
            )}
          </Tabs.Content>

          {/* TAB 5: City Admins */}
          <Tabs.Content value="admins" className="p-6 space-y-6">
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!adminEmail.trim()) return;
                const isUuid =
                  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
                    adminEmail.trim()
                  );
                await assignCityAdmin.mutateAsync({
                  cityId: city.id,
                  payload: isUuid
                    ? { user_id: adminEmail.trim(), role_name: adminRole }
                    : { email: adminEmail.trim(), role_name: adminRole },
                });
                setAdminEmail("");
              }}
              className="flex flex-col gap-3 rounded-xl border border-surface-border bg-surface-secondary/50 p-4 sm:flex-row sm:items-end"
            >
              <div className="flex-1">
                <Input
                  label="Assign City Admin (Email or User ID)"
                  placeholder="blr.admin@reisen.in"
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                  required
                />
              </div>
              <div className="w-full sm:w-48 space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  Role
                </label>
                <select
                  value={adminRole}
                  onChange={(e) => setAdminRole(e.target.value)}
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                >
                  <option value="City Admin">City Admin</option>
                  <option value="Operations Manager">Operations Manager</option>
                  <option value="Support Executive">Support Executive</option>
                </select>
              </div>
              <Button
                type="submit"
                isLoading={assignCityAdmin.isPending}
                leftIcon={<UserPlus className="h-4 w-4" />}
              >
                Assign
              </Button>
            </form>

            {adminsQuery.isLoading ? (
              <LoadingSpinner label="Loading assigned admins..." />
            ) : adminsQuery.isError ? (
              <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <span>{extractApiErrorMessage(adminsQuery.error)}</span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => adminsQuery.refetch()}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry
                </Button>
              </div>
            ) : (
              <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
                {(adminsQuery.data ?? []).map((admin) => (
                  <div
                    key={`${admin.user_id}-${admin.role_name}`}
                    className="flex flex-wrap items-center justify-between gap-3 p-4"
                  >
                    <div>
                      <p className="text-sm font-semibold text-text-primary">
                        {admin.full_name || admin.email || admin.user_id}
                      </p>
                      <p className="text-xs text-text-secondary">
                        {admin.email || admin.mobile_number || admin.user_id} •{" "}
                        <span className="font-semibold text-brand-600">
                          {admin.role_name}
                        </span>
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        revokeCityAdmin.mutate({
                          cityId: city.id,
                          userId: admin.user_id,
                        })
                      }
                      isLoading={revokeCityAdmin.isPending}
                      leftIcon={<Trash2 className="h-3.5 w-3.5 text-status-error" />}
                    >
                      Revoke
                    </Button>
                  </div>
                ))}
                {(adminsQuery.data ?? []).length === 0 && (
                  <p className="p-6 text-center text-sm text-text-muted">
                    No city-scoped admins assigned to {city.name} yet.
                  </p>
                )}
              </div>
            )}
          </Tabs.Content>
        </Tabs.Root>
      </CardContent>

      {/* Verify / Update Compliance Modal */}
      <Modal
        open={!!verifyTarget}
        onOpenChange={(open) => !open && setVerifyTarget(null)}
        title={`Verify: ${verifyTarget?.title || ""}`}
        description={
          verifyTarget
            ? COMPLIANCE_CATEGORY_LABELS[verifyTarget.record_type] ||
              verifyTarget.record_type
            : undefined
        }
      >
        <form onSubmit={handleSaveCompliance} className="space-y-4">
          <label className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-secondary p-3.5 text-sm font-medium">
            <span>Mark as Compliant &amp; Verified</span>
            <input
              type="checkbox"
              checked={compIsCompliant}
              onChange={(e) => setCompIsCompliant(e.target.checked)}
              className="h-4 w-4 accent-brand-500"
            />
          </label>

          <Input
            label="Document Reference / Licence No."
            placeholder="KA-AGG-2026-0042"
            value={compDocRef}
            onChange={(e) => setCompDocRef(e.target.value)}
          />
          <Input
            label="Document URL"
            placeholder="https://docs.reisen.in/compliance/..."
            value={compDocUrl}
            onChange={(e) => setCompDocUrl(e.target.value)}
          />
          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label="Approved Date"
              type="date"
              value={compApprovedAt}
              onChange={(e) => setCompApprovedAt(e.target.value)}
            />
            <Input
              label="Valid From"
              type="date"
              value={compValidFrom}
              onChange={(e) => setCompValidFrom(e.target.value)}
            />
            <Input
              label="Valid Until"
              type="date"
              value={compValidUntil}
              onChange={(e) => setCompValidUntil(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Verification Notes
            </label>
            <textarea
              rows={2}
              value={compNotes}
              onChange={(e) => setCompNotes(e.target.value)}
              placeholder="Officer notes or state authority remarks..."
              className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
            />
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setVerifyTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={updateCompliance.isPending}>
              Save Verification
            </Button>
          </div>
        </form>
      </Modal>

      {/* Add Custom Compliance Modal */}
      <Modal
        open={addCompOpen}
        onOpenChange={setAddCompOpen}
        title="Add Custom Compliance Check"
        description={`Attach an additional regulatory check for ${city.name}.`}
      >
        <form onSubmit={handleCreateCustomCompliance} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Category
            </label>
            <select
              value={newCompType}
              onChange={(e) => setNewCompType(e.target.value)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              {Object.entries(COMPLIANCE_CATEGORY_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <Input
            label="Title"
            placeholder="State Transport NOC"
            value={newCompTitle}
            onChange={(e) => setNewCompTitle(e.target.value)}
            required
          />
          <Input
            label="Description"
            placeholder="Municipal permit requirement"
            value={newCompDesc}
            onChange={(e) => setNewCompDesc(e.target.value)}
          />
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={newCompRequired}
              onChange={(e) => setNewCompRequired(e.target.checked)}
              className="h-4 w-4 accent-brand-500"
            />
            Required for operational authorization
          </label>
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setAddCompOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createCompliance.isPending}>
              Add Check
            </Button>
          </div>
        </form>
      </Modal>
    </Card>
  );
}
