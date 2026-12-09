"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  FileCheck2,
  Search,
  Upload,
} from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Badge } from "@/components/ui/Badge";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useApplyProvider,
  useRentalCities,
  useUploadApplicationDocument,
} from "@/hooks/useRentals";
import { toast } from "@/components/ui/Toast";

const DOC_SLOTS: Array<{ type: string; label: string; required?: boolean }> = [
  { type: "identity_aadhaar", label: "Owner ID Proof (Aadhaar / Passport)", required: true },
  { type: "pan_card", label: "PAN Card (Individual or Business)", required: true },
  { type: "business_registration", label: "Business / Agency Registration" },
  { type: "gst_certificate", label: "GST Certificate (if applicable)" },
  { type: "address_proof", label: "Garage / Office Address Proof" },
  { type: "fleet_insurance", label: "Fleet Commercial Insurance Sample" },
];

export default function ProviderApplyPage() {
  const {
    data: cities = [],
    isLoading: citiesLoading,
    isError: citiesError,
    refetch: refetchCities,
  } = useRentalCities();
  const applyMut = useApplyProvider();
  const uploadDocMut = useUploadApplicationDocument();

  const [tab, setTab] = React.useState<"apply" | "status">("apply");

  // Application creation state
  const [businessName, setBusinessName] = React.useState("");
  const [businessType, setBusinessType] = React.useState<
    "individual" | "agency" | "fleet_operator"
  >("agency");
  const [ownerName, setOwnerName] = React.useState("");
  const [mobileNumber, setMobileNumber] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [primaryCityId, setPrimaryCityId] = React.useState("");
  const [operatingCityIds, setOperatingCityIds] = React.useState<string[]>([]);
  const [businessAddress, setBusinessAddress] = React.useState("");
  const [serviceAreasText, setServiceAreasText] = React.useState("");
  const [yearsInOp, setYearsInOp] = React.useState("");
  const [fleetSizeEst, setFleetSizeEst] = React.useState("");
  const [gstNumber, setGstNumber] = React.useState("");
  const [panNumber, setPanNumber] = React.useState("");
  const [operationalNotes, setOperationalNotes] = React.useState("");

  // Post-submit KYC upload session state
  const [createdApp, setCreatedApp] = React.useState<{
    id: string;
    application_code: string;
    upload_token: string;
    status: string;
  } | null>(null);
  const [uploadedDocTypes, setUploadedDocTypes] = React.useState<Record<string, string>>({});
  const [uploadingSlot, setUploadingSlot] = React.useState<string | null>(null);

  // Public status tracker state
  const [lookupCode, setLookupCode] = React.useState("");
  const [lookupContact, setLookupContact] = React.useState("");
  const [statusLoading, setStatusLoading] = React.useState(false);
  const [statusError, setStatusError] = React.useState<string | null>(null);
  const [statusResult, setStatusResult] = React.useState<{
    application_code: string;
    business_name: string;
    status: string;
    info_request_message?: string | null;
    rejection_reason?: string | null;
    documents_count: number;
    updated_at: string;
  } | null>(null);

  // Resubmit additional info state
  const [resubmitToken, setResubmitToken] = React.useState("");
  const [resubmitNotes, setResubmitNotes] = React.useState("");
  const [resubmitSubmitting, setResubmitSubmitting] = React.useState(false);

  React.useEffect(() => {
    if (!primaryCityId && cities.length > 0) {
      setPrimaryCityId(cities[0].id);
    }
  }, [cities, primaryCityId]);

  const toggleOperatingCity = (id: string) => {
    setOperatingCityIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleSubmitApplication = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!primaryCityId) {
      toast.error("Select a primary city");
      return;
    }
    const areas = serviceAreasText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const opCities = Array.from(new Set([primaryCityId, ...operatingCityIds]));
    const res = await applyMut.mutateAsync({
      business_name: businessName.trim(),
      business_type: businessType,
      owner_name: ownerName.trim(),
      mobile_number: mobileNumber.trim(),
      email: email.trim(),
      primary_city_id: primaryCityId,
      business_address: businessAddress.trim(),
      service_areas: areas,
      operating_city_ids: opCities,
      years_in_operation: yearsInOp ? Number(yearsInOp) : undefined,
      fleet_size_estimate: fleetSizeEst ? Number(fleetSizeEst) : undefined,
      gst_number: gstNumber.trim() || undefined,
      pan_number: panNumber.trim() || undefined,
      operational_notes: operationalNotes.trim() || undefined,
    });
    setCreatedApp({
      id: res.id,
      application_code: res.application_code,
      upload_token: res.upload_token,
      status: res.status,
    });
    toast.success(
      "Application Submitted",
      `Code ${res.application_code} created. Upload KYC verification files below.`
    );
  };

  const handleFileUpload = async (docType: string, file?: File | null) => {
    if (!createdApp || !file) return;
    setUploadingSlot(docType);
    try {
      const uploaded = await uploadDocMut.mutateAsync({
        applicationId: createdApp.id,
        uploadToken: createdApp.upload_token,
        documentType: docType,
        file,
      });
      setUploadedDocTypes((prev) => ({ ...prev, [docType]: uploaded.file_name }));
      toast.success("Document Uploaded", `${uploaded.file_name} saved privately for admin review.`);
    } finally {
      setUploadingSlot(null);
    }
  };

  const handleCheckStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusError(null);
    setStatusLoading(true);
    try {
      const data = await apiClient.get<{
        application_code: string;
        business_name: string;
        status: string;
        info_request_message?: string | null;
        rejection_reason?: string | null;
        documents_count: number;
        updated_at: string;
      }>("/rentals/providers/applications/status", {
        application_code: lookupCode.trim().toUpperCase(),
        contact: lookupContact.trim(),
      });
      setStatusResult(data);
    } catch (err) {
      setStatusResult(null);
      setStatusError(extractApiErrorMessage(err, "Application not found or contact mismatch."));
    } finally {
      setStatusLoading(false);
    }
  };

  const handleResubmitInfo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!statusResult) return;
    setResubmitSubmitting(true);
    try {
      const updated = await apiClient.post<typeof statusResult>(
        "/rentals/providers/applications/resubmit",
        {
          application_code: statusResult.application_code,
          upload_token: resubmitToken.trim(),
          operational_notes: resubmitNotes.trim() || undefined,
        }
      );
      setStatusResult(updated);
      setResubmitNotes("");
      toast.success("Updated information submitted to Reisen Admin");
    } catch (err) {
      toast.error("Resubmission failed", extractApiErrorMessage(err));
    } finally {
      setResubmitSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-surface-secondary">
      <header className="border-b border-surface-border bg-surface-primary">
        <div className="page-container flex h-16 items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link href="/cars" className="text-sm font-medium text-text-secondary hover:text-brand-600 inline-flex items-center gap-1.5">
              <ArrowLeft className="h-4 w-4" />
              Rent a Car
            </Link>
            <span className="text-surface-border">/</span>
            <Link href="/">
              <ReisenLogo size="sm" badge="Partner Onboarding" />
            </Link>
          </div>

          <Link
            href="/auth/provider"
            className="rounded-lg border border-surface-border px-3.5 py-2 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
          >
            Partner Sign In
          </Link>
        </div>
      </header>

      <main className="page-container max-w-4xl py-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold text-text-primary sm:text-3xl">
              Become a Reisen Car Rental Partner
            </h1>
            <p className="mt-1 text-sm text-text-secondary">
              Submit your business application and KYC documents for Reisen Super Admin approval. No
              public sign-ups — approved agencies receive a single-use activation invite link.
            </p>
          </div>
          <div className="flex rounded-xl border border-surface-border bg-surface-primary p-1">
            <button
              type="button"
              onClick={() => setTab("apply")}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                tab === "apply" ? "bg-brand-500 text-white" : "text-text-secondary"
              }`}
            >
              New Application
            </button>
            <button
              type="button"
              onClick={() => setTab("status")}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                tab === "status" ? "bg-brand-500 text-white" : "text-text-secondary"
              }`}
            >
              Track Status
            </button>
          </div>
        </div>

        {tab === "apply" ? (
          createdApp ? (
            <Card className="border-emerald-200">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-emerald-800">
                  <CheckCircle2 className="h-6 w-6 text-emerald-600" />
                  Application Received · {createdApp.application_code}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950 space-y-1.5">
                  <p className="font-bold">Save Your Application Credentials Carefully</p>
                  <p>
                    Application Code:{" "}
                    <span className="font-mono font-bold">{createdApp.application_code}</span>
                  </p>
                  <p>
                    Private Upload / Resubmission Key:{" "}
                    <span className="font-mono break-all font-bold">{createdApp.upload_token}</span>
                  </p>
                  <p className="text-amber-800">
                    All documents are stored privately for authorized Reisen Super Admin review only.
                  </p>
                </div>

                <div className="space-y-3">
                  <h3 className="text-base font-bold text-text-primary flex items-center gap-2">
                    <FileCheck2 className="h-5 w-5 text-brand-500" />
                    Step 2 · Upload Verification Documents
                  </h3>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {DOC_SLOTS.map((slot) => {
                      const savedFile = uploadedDocTypes[slot.type];
                      const isUploading = uploadingSlot === slot.type;
                      return (
                        <div
                          key={slot.type}
                          className="flex flex-col justify-between rounded-xl border border-surface-border bg-surface-secondary/50 p-4 gap-3"
                        >
                          <div>
                            <p className="text-sm font-semibold text-text-primary">
                              {slot.label}
                              {slot.required && <span className="text-brand-600"> *</span>}
                            </p>
                            {savedFile ? (
                              <p className="mt-1 text-xs font-medium text-emerald-700 flex items-center gap-1">
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Uploaded: {savedFile}
                              </p>
                            ) : (
                              <p className="mt-1 text-xs text-text-muted">
                                JPG, PNG, WebP or PDF (max 10 MB)
                              </p>
                            )}
                          </div>

                          <label className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-xs font-semibold text-text-primary hover:bg-surface-secondary">
                            <Upload className="h-3.5 w-3.5 text-brand-500" />
                            <span>
                              {isUploading
                                ? "Uploading..."
                                : savedFile
                                ? "Upload Another Copy"
                                : "Choose File"}
                            </span>
                            <input
                              type="file"
                              accept="image/jpeg,image/png,image/webp,application/pdf"
                              className="hidden"
                              disabled={isUploading}
                              onChange={(e) => {
                                const f = e.target.files?.[0];
                                if (f) handleFileUpload(slot.type, f);
                                e.target.value = "";
                              }}
                            />
                          </label>
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-surface-border pt-4">
                  <Button
                    variant="outline"
                    onClick={() => {
                      setLookupCode(createdApp.application_code);
                      setLookupContact(email);
                      setTab("status");
                    }}
                  >
                    Go to Application Status Tracker
                  </Button>
                  <Link
                    href="/cars"
                    className="text-sm font-semibold text-brand-600 hover:underline"
                  >
                    Return to Rent a Car Marketplace
                  </Link>
                </div>
              </CardContent>
            </Card>
          ) : (
            <form onSubmit={handleSubmitApplication} className="space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Building2 className="h-5 w-5 text-brand-500" />
                    Step 1 · Agency / Fleet Operator Details
                  </CardTitle>
                </CardHeader>
                <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Input
                    label="Business / Agency Name"
                    required
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    placeholder="e.g. Royal Wheels Car Rentals"
                  />

                  <div className="space-y-1.5">
                    <label className="block text-sm font-medium text-text-primary">
                      Business Type
                    </label>
                    <select
                      value={businessType}
                      onChange={(e) =>
                        setBusinessType(
                          e.target.value as "individual" | "agency" | "fleet_operator"
                        )
                      }
                      className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
                    >
                      <option value="agency">Car Rental Agency</option>
                      <option value="fleet_operator">Fleet Operator</option>
                      <option value="individual">Individual Owner</option>
                    </select>
                  </div>

                  <Input
                    label="Owner / Authorized Person Name"
                    required
                    value={ownerName}
                    onChange={(e) => setOwnerName(e.target.value)}
                  />
                  <Input
                    label="Official Mobile Number (10 digits)"
                    required
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value)}
                    placeholder="9876543210"
                  />
                  <Input
                    label="Official Email Address"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="ops@royalwheels.in"
                  />

                  <div className="space-y-1.5">
                    <label className="block text-sm font-medium text-text-primary">
                      Primary City *
                    </label>
                    <select
                      required
                      disabled={citiesLoading}
                      value={primaryCityId}
                      onChange={(e) => setPrimaryCityId(e.target.value)}
                      className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm disabled:opacity-60"
                    >
                      <option value="">
                        {citiesLoading
                          ? "Loading operational cities..."
                          : citiesError
                          ? "Unable to load cities — click Retry below"
                          : cities.length === 0
                          ? "No operational cities active yet"
                          : "Select primary operational city"}
                      </option>
                      {cities.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}, {c.state}
                        </option>
                      ))}
                    </select>
                    {citiesError ? (
                      <p className="text-xs text-red-600 flex items-center gap-2">
                        <span>Could not reach server for cities.</span>
                        <button
                          type="button"
                          onClick={() => refetchCities()}
                          className="font-semibold underline hover:text-red-800"
                        >
                          Retry
                        </button>
                      </p>
                    ) : !citiesLoading && cities.length === 0 ? (
                      <p className="text-xs text-amber-700">
                        No operational cities are authorized yet. An administrator can launch a
                        city in Admin Console → Rent a Car → Operational Cities (or Cities).
                      </p>
                    ) : null}
                  </div>

                  <div className="sm:col-span-2">
                    <Input
                      label="Full Registered Garage / Office Address"
                      required
                      value={businessAddress}
                      onChange={(e) => setBusinessAddress(e.target.value)}
                      placeholder="Plot / Street, Landmark, City, PIN"
                    />
                  </div>

                  <div className="sm:col-span-2 space-y-1.5">
                    <label className="block text-sm font-medium text-text-primary">
                      Additional Cities Served (optional)
                    </label>
                    <div className="flex flex-wrap gap-2">
                      {cities.map((c) => {
                        const selected =
                          c.id === primaryCityId || operatingCityIds.includes(c.id);
                        return (
                          <button
                            key={c.id}
                            type="button"
                            onClick={() => c.id !== primaryCityId && toggleOperatingCity(c.id)}
                            className={`rounded-full px-3 py-1 text-xs font-medium border ${
                              selected
                                ? "border-brand-500 bg-brand-50 text-brand-700"
                                : "border-surface-border bg-surface-primary text-text-secondary"
                            }`}
                          >
                            {c.name}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="sm:col-span-2">
                    <Input
                      label="Service Areas / Hubs (comma-separated)"
                      value={serviceAreasText}
                      onChange={(e) => setServiceAreasText(e.target.value)}
                      placeholder="Airport Terminal 1, City Center, Railway Station"
                    />
                  </div>

                  <Input
                    label="Years in Operation"
                    type="number"
                    min={0}
                    value={yearsInOp}
                    onChange={(e) => setYearsInOp(e.target.value)}
                  />
                  <Input
                    label="Estimated Fleet Size (Cars)"
                    type="number"
                    min={1}
                    value={fleetSizeEst}
                    onChange={(e) => setFleetSizeEst(e.target.value)}
                  />
                  <Input
                    label="PAN Number (optional)"
                    value={panNumber}
                    onChange={(e) => setPanNumber(e.target.value.toUpperCase())}
                    placeholder="ABCDE1234F"
                  />
                  <Input
                    label="GST Number (optional)"
                    value={gstNumber}
                    onChange={(e) => setGstNumber(e.target.value.toUpperCase())}
                  />

                  <div className="sm:col-span-2 space-y-1.5">
                    <label className="block text-sm font-medium text-text-primary">
                      Operational Notes (driver policies, fleet mix, hours)
                    </label>
                    <textarea
                      rows={3}
                      value={operationalNotes}
                      onChange={(e) => setOperationalNotes(e.target.value)}
                      className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
                      placeholder="Tell Reisen Admin about your vehicle mix, operating hours, and chauffeur services..."
                    />
                  </div>
                </CardContent>
              </Card>

              <div className="flex justify-end">
                <Button type="submit" size="lg" isLoading={applyMut.isPending}>
                  Submit Application & Proceed to KYC Upload
                </Button>
              </div>
            </form>
          )
        ) : (
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Search className="h-5 w-5 text-brand-500" />
                  Track Application Status
                </CardTitle>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleCheckStatus} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <Input
                    label="Application Code"
                    required
                    value={lookupCode}
                    onChange={(e) => setLookupCode(e.target.value.toUpperCase())}
                    placeholder="APP-XXXXXXXX"
                  />
                  <Input
                    label="Registered Email or Mobile"
                    required
                    value={lookupContact}
                    onChange={(e) => setLookupContact(e.target.value)}
                    placeholder="ops@agency.in or 9876543210"
                  />
                  <div className="flex items-end">
                    <Button type="submit" className="w-full" isLoading={statusLoading}>
                      Check Status
                    </Button>
                  </div>
                </form>

                {statusError && (
                  <div className="mt-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    {statusError}
                  </div>
                )}

                {statusResult && (
                  <div className="mt-5 rounded-xl border border-surface-border bg-surface-secondary p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-bold text-text-primary">{statusResult.business_name}</p>
                        <p className="text-xs font-mono text-text-muted">
                          {statusResult.application_code} · {statusResult.documents_count} docs
                          uploaded
                        </p>
                      </div>
                      <Badge
                        variant={
                          statusResult.status === "approved"
                            ? "success"
                            : statusResult.status === "rejected" || statusResult.status === "suspended"
                            ? "error"
                            : "warning"
                        }
                      >
                        {statusResult.status.replace(/_/g, " ")}
                      </Badge>
                    </div>

                    {statusResult.rejection_reason && (
                      <p className="rounded-lg bg-red-50 p-3 text-xs text-red-800">
                        <strong>Reason:</strong> {statusResult.rejection_reason}
                      </p>
                    )}

                    {statusResult.info_request_message && (
                      <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950 space-y-3">
                        <p>
                          <strong>Admin Requested Additional Info:</strong>{" "}
                          {statusResult.info_request_message}
                        </p>
                        <form onSubmit={handleResubmitInfo} className="space-y-3">
                          <Input
                            label="Your Private Upload / Resubmission Token"
                            required
                            value={resubmitToken}
                            onChange={(e) => setResubmitToken(e.target.value)}
                            placeholder="Paste the upload_token saved during application"
                          />
                          <textarea
                            rows={2}
                            value={resubmitNotes}
                            onChange={(e) => setResubmitNotes(e.target.value)}
                            placeholder="Clarification / response for Reisen Admin..."
                            className="w-full rounded-lg border border-surface-border bg-white px-3 py-2 text-xs"
                          />
                          <Button type="submit" size="sm" isLoading={resubmitSubmitting}>
                            Resubmit for Review
                          </Button>
                        </form>
                      </div>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        )}
      </main>
    </div>
  );
}
