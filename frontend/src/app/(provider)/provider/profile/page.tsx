"use client";

import * as React from "react";
import { Building2, CheckCircle2, FileText, ImagePlus, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  resolveRentalMediaUrl,
  useProviderProfile,
  useRentalCities,
  useUpdateProviderProfile,
  useUploadProviderLogo,
} from "@/hooks/useRentals";

export default function ProviderProfilePage() {
  const { data: profile, isLoading } = useProviderProfile();
  const { data: cities = [] } = useRentalCities();
  const updateMut = useUpdateProviderProfile();
  const uploadLogoMut = useUploadProviderLogo();

  const [businessName, setBusinessName] = React.useState("");
  const [ownerName, setOwnerName] = React.useState("");
  const [contactPhone, setContactPhone] = React.useState("");
  const [businessAddress, setBusinessAddress] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [serviceAreasText, setServiceAreasText] = React.useState("");
  const [selectedCityIds, setSelectedCityIds] = React.useState<string[]>([]);
  const [pickupDropPolicy, setPickupDropPolicy] = React.useState("");
  const [cancellationPolicy, setCancellationPolicy] = React.useState("");
  const [gstNumber, setGstNumber] = React.useState("");
  const [panNumber, setPanNumber] = React.useState("");
  const [hoursSummary, setHoursSummary] = React.useState("07:00 AM - 10:00 PM Daily");

  React.useEffect(() => {
    if (!profile) return;
    setBusinessName(profile.business_name || "");
    setOwnerName(profile.owner_name || "");
    setContactPhone(profile.contact_phone || "");
    setBusinessAddress(profile.business_address || "");
    setDescription(profile.description || "");
    setServiceAreasText((profile.service_areas || []).join(", "));
    setSelectedCityIds((profile.service_cities || []).map((c) => c.city_id));
    setPickupDropPolicy(profile.pickup_drop_policy || "");
    setCancellationPolicy(profile.cancellation_policy || "");
    setGstNumber(profile.gst_number || "");
    setPanNumber(profile.pan_number || "");
    const oh = profile.operating_hours as Record<string, unknown> | undefined;
    if (oh && typeof oh.summary === "string") {
      setHoursSummary(oh.summary);
    }
  }, [profile]);

  if (isLoading || !profile) {
    return (
      <div className="flex min-h-[260px] items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  const logoUrl = resolveRentalMediaUrl(profile.logo_url);

  const toggleCity = (cid: string) => {
    setSelectedCityIds((prev) =>
      prev.includes(cid) ? prev.filter((x) => x !== cid) : [...prev, cid]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const serviceAreas = serviceAreasText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    await updateMut.mutateAsync({
      business_name: businessName.trim(),
      owner_name: ownerName.trim(),
      contact_phone: contactPhone.trim(),
      business_address: businessAddress.trim(),
      description: description.trim() || undefined,
      service_areas: serviceAreas,
      service_city_ids: selectedCityIds.length > 0 ? selectedCityIds : [profile.primary_city_id],
      operating_hours: { summary: hoursSummary.trim() },
      pickup_drop_policy: pickupDropPolicy.trim() || undefined,
      cancellation_policy: cancellationPolicy.trim() || undefined,
      gst_number: gstNumber.trim() || undefined,
      pan_number: panNumber.trim() || undefined,
    });
  };

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Partner Business Profile & KYC</h1>
          <p className="text-sm text-text-secondary">
            Manage your agency branding, operating cities, handover policies, and compliance status.
          </p>
        </div>
        {profile.is_verified ? (
          <Badge variant="success">
            <ShieldCheck className="h-3.5 w-3.5" />
            Verified Partner
          </Badge>
        ) : (
          <Badge variant="warning">{profile.status}</Badge>
        )}
      </div>

      {/* Agency Logo Upload */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Building2 className="h-5 w-5 text-brand-500" />
            Agency Branding & Logo
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-5">
          {logoUrl ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={logoUrl}
              alt={profile.business_name}
              className="h-20 w-20 rounded-2xl border border-surface-border object-cover"
            />
          ) : (
            <div className="flex h-20 w-20 items-center justify-center rounded-2xl bg-brand-100 text-xl font-bold text-brand-700">
              {profile.business_name.slice(0, 2).toUpperCase()}
            </div>
          )}
          <div className="space-y-2">
            <p className="text-sm font-semibold text-text-primary">{profile.business_name}</p>
            <p className="text-xs text-text-secondary">
              Registered Email: {profile.contact_email} · Primary City:{" "}
              {profile.primary_city_name || "Assigned"}
            </p>
            <label className="inline-flex h-9 cursor-pointer items-center gap-2 rounded-lg border border-surface-border bg-surface-primary px-3 text-xs font-semibold text-text-primary hover:bg-surface-secondary">
              <ImagePlus className="h-3.5 w-3.5 text-brand-500" />
              <span>{uploadLogoMut.isPending ? "Uploading..." : "Upload / Change Logo"}</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                disabled={uploadLogoMut.isPending}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) uploadLogoMut.mutate(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </CardContent>
      </Card>

      {/* Business Details Form */}
      <form onSubmit={handleSave} className="space-y-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Operational Details & Policies</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input
              label="Business Name"
              required
              value={businessName}
              onChange={(e) => setBusinessName(e.target.value)}
            />
            <Input
              label="Owner / Representative Name"
              required
              value={ownerName}
              onChange={(e) => setOwnerName(e.target.value)}
            />
            <Input
              label="Customer Contact Phone (10 digits)"
              required
              value={contactPhone}
              onChange={(e) => setContactPhone(e.target.value)}
            />
            <Input
              label="Operating Hours Summary"
              value={hoursSummary}
              onChange={(e) => setHoursSummary(e.target.value)}
            />

            <div className="sm:col-span-2">
              <Input
                label="Garage / Office Address"
                required
                value={businessAddress}
                onChange={(e) => setBusinessAddress(e.target.value)}
              />
            </div>

            <div className="sm:col-span-2 space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Service Cities
              </label>
              <div className="flex flex-wrap gap-2">
                {cities.map((c) => {
                  const selected = selectedCityIds.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => toggleCity(c.id)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium ${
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
                label="Local Pickup Zones / Service Areas (comma-separated)"
                value={serviceAreasText}
                onChange={(e) => setServiceAreasText(e.target.value)}
              />
            </div>

            <Input
              label="GST Number (editing triggers re-verification)"
              value={gstNumber}
              onChange={(e) => setGstNumber(e.target.value.toUpperCase())}
            />
            <Input
              label="PAN Number (editing triggers re-verification)"
              value={panNumber}
              onChange={(e) => setPanNumber(e.target.value.toUpperCase())}
            />

            <div className="sm:col-span-2 space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                About Agency
              </label>
              <textarea
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
              />
            </div>

            <div className="sm:col-span-2 space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Default Pickup & Handover Policy
              </label>
              <textarea
                rows={2}
                value={pickupDropPolicy}
                onChange={(e) => setPickupDropPolicy(e.target.value)}
                placeholder="ID verification, doorstep delivery availability, fuel check..."
                className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
              />
            </div>

            <div className="sm:col-span-2 space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Default Cancellation Policy
              </label>
              <textarea
                rows={2}
                value={cancellationPolicy}
                onChange={(e) => setCancellationPolicy(e.target.value)}
                className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
              />
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <Button type="submit" size="lg" isLoading={updateMut.isPending}>
            Save Profile & Policies
          </Button>
        </div>
      </form>

      {/* Submitted KYC Documents Summary */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FileText className="h-5 w-5 text-brand-500" />
            Verification Documents on File
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs">
          {profile.documents.length === 0 ? (
            <p className="text-text-muted">No documents on file.</p>
          ) : (
            profile.documents.map((doc) => (
              <div
                key={doc.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-surface-border p-3"
              >
                <div>
                  <p className="font-semibold capitalize text-text-primary">
                    {doc.document_type.replace(/_/g, " ")} — {doc.file_name}
                  </p>
                  {doc.rejection_reason && (
                    <p className="text-red-600">{doc.rejection_reason}</p>
                  )}
                </div>
                <Badge
                  variant={
                    doc.status === "verified"
                      ? "success"
                      : doc.status === "rejected"
                      ? "error"
                      : "info"
                  }
                >
                  {doc.status === "verified" && <CheckCircle2 className="h-3 w-3" />}
                  {doc.status}
                </Badge>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
