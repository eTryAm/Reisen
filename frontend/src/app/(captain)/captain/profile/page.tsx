"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bike,
  FileText,
  LogOut,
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
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useLogout } from "@/hooks/useAuth";
import { useActiveCities } from "@/hooks/usePassenger";
import {
  useCaptainProfile,
  useUpdateCaptainProfile,
  useUpsertCaptainVehicle,
} from "@/hooks/useCaptain";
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
  const citiesQuery = useActiveCities();
  const updateProfile = useUpdateCaptainProfile();
  const upsertVehicle = useUpsertCaptainVehicle();

  const [fullName, setFullName] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [cityId, setCityId] = React.useState("");

  const [regNumber, setRegNumber] = React.useState("");
  const [make, setMake] = React.useState("");
  const [model, setModel] = React.useState("");
  const [color, setColor] = React.useState("");
  const [year, setYear] = React.useState("2023");

  React.useEffect(() => {
    const p = profileQuery.data;
    if (!p) return;
    setFullName(p.full_name || "");
    setEmail(p.email || "");
    setCityId(p.city_id || "");

    const v = p.vehicles?.[0];
    if (v) {
      setRegNumber(v.registration_number || "");
      setMake(v.make || "");
      setModel(v.model || "");
      setColor(v.color || "");
      setYear(String(v.year || 2023));
    }
  }, [profileQuery.data]);

  if (profileQuery.isLoading) {
    return (
      <div className="py-16">
        <LoadingSpinner label="Loading captain profile..." />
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
  const cities = citiesQuery.data ?? [];

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    await updateProfile.mutateAsync({
      full_name: fullName.trim() || null,
      email: email.trim() || null,
      city_id: cityId || null,
    });
  };

  const handleSaveVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!regNumber.trim() || !make.trim() || !model.trim() || !color.trim()) {
      return;
    }
    await upsertVehicle.mutateAsync({
      registration_number: regNumber.trim().toUpperCase(),
      make: make.trim(),
      model: model.trim(),
      color: color.trim(),
      year: Number(year) || 2023,
      vehicle_type: "motorcycle",
    });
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
                  {profile.full_name || "Captain Onboarding"}
                </h1>
                <Badge variant={statusBadgeVariant[profile.status]}>
                  <ShieldCheck className="h-3 w-3" />
                  <span className="capitalize">
                    {profile.status.replace("_", " ")}
                  </span>
                </Badge>
              </div>
              <p className="text-sm text-text-secondary">
                {profile.mobile_number} •{" "}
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

      {/* Personal & Operating City Form */}
      <Card>
        <CardHeader>
          <CardTitle>Personal Details &amp; Operating City</CardTitle>
          <CardDescription>
            Select an authorized city to receive ride offers in that area.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveProfile} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Full Name"
                placeholder="Vikram Nair"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
              <Input
                label="Email Address"
                type="email"
                placeholder="captain@reisen.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Operating City
              </label>
              <select
                value={cityId}
                onChange={(e) => setCityId(e.target.value)}
                required
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="">Select active city...</option>
                {cities.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.state})
                  </option>
                ))}
              </select>
            </div>

            <div className="flex justify-end">
              <Button type="submit" isLoading={updateProfile.isPending}>
                Save Profile &amp; City
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Registered Two-Wheeler Form */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bike className="h-5 w-5 text-brand-500" />
            Registered Two-Wheeler
          </CardTitle>
          <CardDescription>
            Provide your bike or scooter details displayed to passengers after
            ride acceptance.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveVehicle} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Registration Number"
                placeholder="KA-03-MN-4829"
                value={regNumber}
                onChange={(e) => setRegNumber(e.target.value.toUpperCase())}
                required
              />
              <Input
                label="Make"
                placeholder="Honda"
                value={make}
                onChange={(e) => setMake(e.target.value)}
                required
              />
              <Input
                label="Model"
                placeholder="Activa 6G"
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

            <div className="flex justify-end">
              <Button type="submit" isLoading={upsertVehicle.isPending}>
                Save Vehicle Details
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {profile.status !== "approved" && (
        <Card className="border-brand-200 bg-brand-50/40">
          <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4 text-sm">
            <div>
              <p className="font-semibold text-text-primary">
                Next Step: Minimal KYC Verification (1 Document)
              </p>
              <p className="text-xs text-text-secondary">
                Upload your Driving Licence (only 1 document required right now)
                so an Admin can approve your captain account.
              </p>
            </div>
            <Link
              href="/captain/documents"
              className="inline-flex items-center gap-2 rounded-lg bg-brand-500 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-600"
            >
              <FileText className="h-3.5 w-3.5" />
              Open Minimal KYC
            </Link>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
