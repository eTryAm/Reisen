"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bike,
  CheckCircle2,
  FileText,
  LogOut,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Star,
  User,
} from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PhoneInput } from "@/components/shared/PhoneInput";
import { VehicleIllustration } from "@/components/shared/VehicleIllustration";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useLogout } from "@/hooks/useAuth";
import { AccountSecurityCard } from "@/components/auth/AccountSecurityCard";
import { useActiveCities } from "@/hooks/usePassenger";
import { usePublicVehicleCategories } from "@/hooks/useVehicleCategories";
import {
  useActivateCaptainVehicle,
  useCaptainDocuments,
  useCaptainProfile,
  useUpdateCaptainProfile,
  useUpsertCaptainVehicle,
} from "@/hooks/useCaptain";
import { toast } from "@/components/ui/Toast";
import { cn } from "@/lib/utils";
import { CaptainStatus } from "@/types";

const statusBadgeVariant: Record<CaptainStatus, BadgeProps["variant"]> = {
  pending_verification: "warning",
  approved: "success",
  rejected: "error",
  suspended: "default",
};

export default function CaptainProfilePage() {
  const logout = useLogout();
  const profileQuery = useCaptainProfile();
  const docsQuery = useCaptainDocuments();
  const citiesQuery = useActiveCities();
  const updateProfile = useUpdateCaptainProfile();
  const upsertVehicle = useUpsertCaptainVehicle();
  const activateVehicle = useActivateCaptainVehicle();

  const [fullName, setFullName] = React.useState("");
  const [mobile, setMobile] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [cityId, setCityId] = React.useState("");

  const categoriesQuery = usePublicVehicleCategories(cityId || null);

  const [selectedCatSlug, setSelectedCatSlug] = React.useState("bike");
  const [regNumber, setRegNumber] = React.useState("");
  const [make, setMake] = React.useState("");
  const [model, setModel] = React.useState("");
  const [color, setColor] = React.useState("");
  const [year, setYear] = React.useState("2023");
  const [savingAll, setSavingAll] = React.useState(false);

  React.useEffect(() => {
    const p = profileQuery.data;
    if (!p) return;
    setFullName(p.full_name || "");
    const cleanMob = (p.mobile_number || "").replace(/\D/g, "");
    setMobile(cleanMob.length === 12 && cleanMob.startsWith("91") ? cleanMob.slice(2) : cleanMob.slice(-10));
    setEmail(p.email || "");
    setCityId(p.city_id || "");

    const v = p.vehicles?.find((item) => item.is_active) ?? p.vehicles?.[0];
    if (v) {
      setSelectedCatSlug(v.vehicle_category_slug || "bike");
      setRegNumber(v.registration_number || "");
      setMake(v.make || "");
      setModel(v.model || "");
      setColor(v.color || "");
      setYear(String(v.year || 2023));
    }
  }, [profileQuery.data]);

  const cities = React.useMemo(() => citiesQuery.data ?? [], [citiesQuery.data]);

  // Auto-select if only one active operating city exists and none chosen yet
  React.useEffect(() => {
    if (!cityId && cities.length === 1) {
      setCityId(cities[0].id);
    }
  }, [cityId, cities]);

  if (profileQuery.isLoading) {
    return (
      <div className="py-16">
        <LoadingSpinner label="Loading captain onboarding..." />
      </div>
    );
  }

  if (profileQuery.isError) {
    return (
      <Card className="mx-auto max-w-3xl border-red-200 bg-red-50/40">
        <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
          <AlertTriangle className="h-8 w-8 text-status-error" />
          <p className="text-sm font-semibold text-text-primary">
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

  const profile = profileQuery.data!;
  const docs = docsQuery.data ?? profile.documents ?? [];
  const aadhaarFrontOk = docs.some(
    (d) => d.document_type === "aadhaar_front" && d.status !== "rejected"
  );
  const aadhaarBackOk = docs.some(
    (d) => d.document_type === "aadhaar_back" && d.status !== "rejected"
  );
  const drivingLicenseDoc = docs.find(
    (d) => d.document_type === "driving_license_front"
  );
  const licenceOrExemptionOk = Boolean(
    (drivingLicenseDoc && drivingLicenseDoc.status !== "rejected") ||
      (profile.has_driving_license === false &&
        profile.no_license_sanction &&
        profile.no_license_statement)
  );
  const declarationOk = Boolean(profile.kyc_declaration_accepted);

  const step1Done = Boolean(profile.full_name && profile.mobile_number && profile.city_id);
  const step2Done = (profile.vehicles?.length ?? 0) > 0;
  const step3Done = Boolean(
    profile.kyc_complete ||
      (aadhaarFrontOk && aadhaarBackOk && licenceOrExemptionOk && declarationOk)
  );
  const allStepsSubmitted = step1Done && step2Done && step3Done;

  const hasBikeInputs =
    Boolean(regNumber.trim()) ||
    Boolean(make.trim()) ||
    Boolean(model.trim()) ||
    Boolean(color.trim());
  const bikeInputsComplete =
    Boolean(regNumber.trim()) &&
    Boolean(make.trim()) &&
    Boolean(model.trim()) &&
    Boolean(color.trim());

  const handleSaveProfileAndVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fullName.trim()) {
      toast.error("Full name required", "Please enter your full name.");
      return;
    }
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      toast.error(
        "Mobile number required",
        "Enter your 10-digit Indian mobile number so riders can call you at pickup."
      );
      return;
    }
    if (!cityId) {
      toast.error("Operating city required", "Please select your operating city.");
      return;
    }
    if (hasBikeInputs && !bikeInputsComplete) {
      toast.error(
        "Complete two-wheeler details",
        "Fill Registration Number, Make, Model, and Color to save your bike."
      );
      return;
    }

    setSavingAll(true);
    try {
      await updateProfile.mutateAsync({
        full_name: fullName.trim(),
        mobile_number: `+91${mobile}`,
        email: email.trim() || null,
        city_id: cityId,
      });

      if (bikeInputsComplete) {
        const chosenCat = (categoriesQuery.data ?? []).find(
          (c) => c.slug === selectedCatSlug
        );
        await upsertVehicle.mutateAsync({
          registration_number: regNumber.trim().toUpperCase(),
          make: make.trim(),
          model: model.trim(),
          color: color.trim(),
          year: Number(year) || 2023,
          vehicle_category_id: chosenCat?.id ?? null,
          vehicle_category_slug: selectedCatSlug,
          vehicle_type:
            selectedCatSlug === "bike" ? "motorcycle" : selectedCatSlug,
        });
      }
    } finally {
      setSavingAll(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Card>
        <CardContent className="flex flex-col justify-between gap-4 p-6 sm:flex-row sm:items-center">
          <div className="flex items-center gap-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-slate-900 text-brand-400">
              <User className="h-8 w-8" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold text-text-primary">
                  {profile.full_name || "Become a Reisen Captain"}
                </h1>
                <Badge variant={statusBadgeVariant[profile.status]}>
                  <ShieldCheck className="h-3 w-3" />
                  <span className="capitalize">
                    {profile.status.replace("_", " ")}
                  </span>
                </Badge>
              </div>
              <p className="text-sm text-text-secondary">
                {profile.mobile_number || profile.email || "Add mobile number below"} •{" "}
                {profile.city_name || "Select operating city below"}
              </p>
              <p className="mt-1 flex items-center gap-2 text-xs text-text-muted">
                <span className="inline-flex items-center gap-1 font-medium text-amber-600">
                  <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-500" />
                  {profile.rating_average.toFixed(2)}
                </span>
                <span>• {profile.total_rides} completed rides</span>
              </p>
            </div>
          </div>
          <Button
            variant="outline"
            onClick={logout}
            leftIcon={<LogOut className="h-4 w-4" />}
          >
            Sign Out
          </Button>
        </CardContent>
      </Card>

      {/* 3-Step Onboarding Progress Header */}
      <div className="grid gap-3 sm:grid-cols-3">
        {[
          { label: "1. Profile & City", done: step1Done },
          { label: "2. Two-Wheeler", done: step2Done },
          { label: "3. KYC & Declaration", done: step3Done },
        ].map((step) => (
          <div
            key={step.label}
            className={cn(
              "flex items-center justify-between rounded-xl border px-4 py-3 text-sm font-medium",
              step.done
                ? "border-green-200 bg-green-50/70 text-green-900"
                : "border-surface-border bg-white text-text-primary"
            )}
          >
            <span>{step.label}</span>
            {step.done ? (
              <CheckCircle2 className="h-4 w-4 text-status-success" />
            ) : (
              <span className="text-xs font-semibold text-amber-600">
                Required
              </span>
            )}
          </div>
        ))}
      </div>

      {/* Submitted Banner */}
      {allStepsSubmitted && profile.status !== "approved" && (
        <Card className="border-green-300 bg-green-50/60">
          <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
            <div className="space-y-1">
              <p className="flex items-center gap-2 text-sm font-bold text-green-950">
                <CheckCircle2 className="h-4 w-4 text-status-success" />
                Application Submitted — Waiting for Admin Approval
              </p>
              <p className="text-xs text-green-900">
                Your operating city, bike details, Aadhaar KYC, licence status,
                and legal declaration are on file. You will receive a live alert
                on the Captain Dashboard as soon as an Admin approves your account.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  profileQuery.refetch();
                  docsQuery.refetch();
                }}
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              >
                Check Status
              </Button>
              <Link href="/captain">
                <Button size="sm">Open Dashboard</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Steps 1 & 2 Unified Form */}
      <form onSubmit={handleSaveProfileAndVehicle} className="space-y-6">
        <Card id="step-profile">
          <CardHeader>
            <CardTitle>Step 1: Personal Details &amp; Operating City</CardTitle>
            <CardDescription>
              Choose the city where you will accept two-wheeler rides.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Full Name"
                placeholder="Vikram Nair"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
              <PhoneInput
                label="Mobile Number (Required for Pickup Calls)"
                value={mobile}
                onChange={setMobile}
              />
            </div>

            <Input
              label="Email Address (Optional)"
              type="email"
              placeholder="captain@reisen.in"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="block text-sm font-medium text-text-primary">
                  Operating City
                </label>
                {citiesQuery.isLoading ? (
                  <span className="text-xs text-text-muted">Loading cities...</span>
                ) : (
                  <span className="text-xs text-text-muted">
                    {cities.length} active {cities.length === 1 ? "city" : "cities"}
                  </span>
                )}
              </div>

              {citiesQuery.isError ? (
                <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                  <span>Failed to load active cities.</span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => citiesQuery.refetch()}
                  >
                    Retry
                  </Button>
                </div>
              ) : cities.length === 0 && !citiesQuery.isLoading ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  <span>
                    No operating cities are active yet. Ask your Admin to quick-launch
                    your city in Admin Console -&gt; Cities.
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => citiesQuery.refetch()}
                    leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                  >
                    Refresh
                  </Button>
                </div>
              ) : (
                <>
                  {cities.length <= 8 && (
                    <div className="flex flex-wrap gap-2">
                      {cities.map((c) => {
                        const active = c.id === cityId;
                        return (
                          <button
                            key={c.id}
                            type="button"
                            onClick={() => setCityId(c.id)}
                            className={cn(
                              "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors",
                              active
                                ? "border-brand-500 bg-brand-500 text-white shadow-sm"
                                : "border-surface-border bg-surface-secondary text-text-primary hover:border-brand-300"
                            )}
                          >
                            <MapPin className="h-3 w-3" />
                            {c.name}
                          </button>
                        );
                      })}
                    </div>
                  )}

                  <select
                    value={cityId}
                    onChange={(e) => setCityId(e.target.value)}
                    required
                    aria-label="Operating City"
                    className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                  >
                    <option value="">
                      {citiesQuery.isLoading
                        ? "Loading active cities..."
                        : "Select operating city..."}
                    </option>
                    {cities.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.state})
                      </option>
                    ))}
                  </select>
                </>
              )}
            </div>
          </CardContent>
        </Card>

        <Card id="step-vehicle">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Bike className="h-5 w-5 text-brand-500" />
              Step 2: Vehicle Category &amp; Details
            </CardTitle>
            <CardDescription>
              Select your ride category (Bike, E-Rickshaw, etc.) and register your
              vehicle details. Only ride requests matching your active approved
              category will be dispatched to you.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* Registered Vehicles Switcher */}
            {(profile.vehicles?.length ?? 0) > 0 && (
              <div className="space-y-2 rounded-xl border border-surface-border bg-surface-secondary/50 p-3.5">
                <p className="text-xs font-bold uppercase tracking-wider text-text-secondary">
                  Your Registered Vehicles
                </p>
                <div className="space-y-2">
                  {profile.vehicles.map((veh) => {
                    const appStatus = veh.approval_status || "approved";
                    return (
                      <div
                        key={veh.id}
                        className={cn(
                          "flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-white p-3",
                          veh.is_active
                            ? "border-brand-400 shadow-sm"
                            : "border-surface-border"
                        )}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <VehicleIllustration
                            iconKey={veh.vehicle_category_slug || "bike"}
                            className="h-8 w-10"
                          />
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-bold text-text-primary">
                                {veh.year} {veh.make} {veh.model}
                              </span>
                              <Badge variant="brand">
                                {veh.vehicle_category_name || "Bike"}
                              </Badge>
                              {veh.is_active && (
                                <Badge variant="success">Active</Badge>
                              )}
                              {appStatus === "pending_verification" && (
                                <Badge variant="warning">Pending Approval</Badge>
                              )}
                              {appStatus === "rejected" && (
                                <Badge variant="error">Rejected</Badge>
                              )}
                            </div>
                            <p className="text-xs text-text-secondary">
                              Plate:{" "}
                              <span className="font-mono font-semibold">
                                {veh.registration_number}
                              </span>{" "}
                              • {veh.color}
                            </p>
                            {veh.rejection_reason && (
                              <p className="mt-0.5 text-[11px] text-status-error">
                                Reason: {veh.rejection_reason}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {!veh.is_active && appStatus === "approved" && (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              isLoading={activateVehicle.isPending}
                              onClick={() => activateVehicle.mutate(veh.id)}
                            >
                              Switch to This
                            </Button>
                          )}
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setSelectedCatSlug(
                                veh.vehicle_category_slug || "bike"
                              );
                              setRegNumber(veh.registration_number);
                              setMake(veh.make);
                              setModel(veh.model);
                              setColor(veh.color);
                              setYear(String(veh.year));
                            }}
                          >
                            Edit
                          </Button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Category Selection */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="block text-sm font-medium text-text-primary">
                  Vehicle Category
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setRegNumber("");
                    setMake("");
                    setModel("");
                    setColor("");
                    setYear("2024");
                  }}
                  className="text-xs font-semibold text-brand-600 hover:underline"
                >
                  + Add New Vehicle
                </button>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-3">
                {(categoriesQuery.data && categoriesQuery.data.length > 0
                  ? categoriesQuery.data
                  : [
                      {
                        id: "bike",
                        slug: "bike",
                        display_name: "Bike",
                        icon_key: "bike",
                        tagline: "Two-wheeler rides",
                        is_active: true,
                        is_coming_soon: false,
                        is_bookable: true,
                      },
                      {
                        id: "e_rickshaw",
                        slug: "e_rickshaw",
                        display_name: "E-Rickshaw",
                        icon_key: "e_rickshaw",
                        tagline: "Electric 3-wheeler",
                        is_active: true,
                        is_coming_soon: false,
                        is_bookable: true,
                      },
                    ]
                ).map((cat) => {
                  const disabled = cat.is_coming_soon || !cat.is_active;
                  const active = selectedCatSlug === cat.slug && !disabled;
                  return (
                    <button
                      key={cat.slug}
                      type="button"
                      disabled={disabled}
                      onClick={() => {
                        if (!disabled) setSelectedCatSlug(cat.slug);
                      }}
                      className={cn(
                        "flex items-center gap-2.5 rounded-xl border p-3 text-left transition-all",
                        active
                          ? "border-2 border-brand-500 bg-brand-50/40 shadow-sm"
                          : disabled
                          ? "cursor-not-allowed border-surface-border/70 bg-slate-50 opacity-65"
                          : "border-surface-border bg-white hover:border-brand-300"
                      )}
                    >
                      <VehicleIllustration
                        iconKey={cat.icon_key}
                        className="h-8 w-10"
                      />
                      <div className="min-w-0">
                        <p className="truncate text-xs font-bold text-text-primary">
                          {cat.display_name}
                        </p>
                        <p className="truncate text-[10px] text-text-muted">
                          {cat.is_coming_soon
                            ? "Coming Soon"
                            : cat.tagline || "Active"}
                        </p>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Registration Number"
                placeholder={
                  selectedCatSlug === "e_rickshaw"
                    ? "DL-1E-RT-2041"
                    : "DL-05-AB-4829"
                }
                value={regNumber}
                onChange={(e) => setRegNumber(e.target.value.toUpperCase())}
                required
              />
              <Input
                label="Make"
                placeholder={
                  selectedCatSlug === "e_rickshaw" ? "Mahindra" : "Honda"
                }
                value={make}
                onChange={(e) => setMake(e.target.value)}
                required
              />
              <Input
                label="Model"
                placeholder={
                  selectedCatSlug === "e_rickshaw" ? "Treo Yaari" : "Activa 6G"
                }
                value={model}
                onChange={(e) => setModel(e.target.value)}
                required
              />
              <Input
                label="Color"
                placeholder="Matte Grey"
                value={color}
                onChange={(e) => setColor(e.target.value)}
                required
              />
              <Input
                label="Model Year"
                type="number"
                min={2010}
                max={2030}
                value={year}
                onChange={(e) => setYear(e.target.value)}
                required
              />
            </div>

            <div className="flex justify-end pt-1">
              <Button
                type="submit"
                size="lg"
                isLoading={
                  savingAll || updateProfile.isPending || upsertVehicle.isPending
                }
              >
                Save Profile, City &amp; Vehicle
              </Button>
            </div>
          </CardContent>
        </Card>
      </form>

      {/* Step 3: Aadhaar Card + Licence / No-Licence Sanction + Legal Declaration */}
      <Card id="step-kyc" className="border-brand-200">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-brand-500" />
                Step 3: Aadhaar KYC, Licence &amp; Legal Declaration
              </CardTitle>
              <CardDescription>
                Upload Aadhaar Front &amp; Back, choose Driving Licence or the
                No-Licence Sanction &amp; Statement option, and accept the
                indemnity declaration.
              </CardDescription>
            </div>
            <Badge variant={step3Done ? "success" : "warning"}>
              {step3Done ? "Complete" : "Action Needed"}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-2.5 text-xs sm:grid-cols-2">
            {[
              { label: "Aadhaar Card (Front)", ok: aadhaarFrontOk },
              { label: "Aadhaar Card (Back)", ok: aadhaarBackOk },
              {
                label:
                  profile.has_driving_license === false
                    ? "No-Licence Sanction & Statement"
                    : "Driving Licence (Front)",
                ok: licenceOrExemptionOk,
              },
              { label: "Legal Indemnity Declaration", ok: declarationOk },
            ].map((item) => (
              <div
                key={item.label}
                className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-secondary/60 px-3 py-2.5"
              >
                <span className="font-medium text-text-primary">
                  {item.label}
                </span>
                <Badge variant={item.ok ? "success" : "warning"}>
                  {item.ok ? "Saved" : "Pending"}
                </Badge>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-text-secondary">
              {docs.length} document{docs.length === 1 ? "" : "s"} currently
              uploaded and stored securely for Admin review.
            </p>
            <Link href="/captain/documents">
              <Button type="button" variant={step3Done ? "outline" : "primary"}>
                {step3Done
                  ? "Review KYC & Declaration →"
                  : "Upload Aadhaar, DL / Declaration →"}
              </Button>
            </Link>
          </div>
        </CardContent>
      </Card>

      <AccountSecurityCard
        mobileNumber={profile.mobile_number}
        roleLabel="going online & passenger pickup calls"
      />
    </div>
  );
}
