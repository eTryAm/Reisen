"use client";

import * as React from "react";
import * as Tabs from "@radix-ui/react-tabs";
import { AlertTriangle, Edit3, IndianRupee, Percent, Plus } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { extractApiErrorMessage, useAdminCities } from "@/hooks/useAdmin";
import {
  useCommissionConfigurations,
  useCreateCommissionConfiguration,
  useCreateFareConfiguration,
  useFareConfigurations,
  useUpdateCommissionConfiguration,
  useUpdateFareConfiguration,
} from "@/hooks/usePlatform";
import { useAdminVehicleCategories } from "@/hooks/useVehicleCategories";
import { FareConfiguration } from "@/types";
import { cn, formatINR } from "@/lib/utils";

export default function AdminFarePage() {
  const [tab, setTab] = React.useState<"fares" | "commissions">("fares");
  const [categoryFilter, setCategoryFilter] = React.useState("all");

  const citiesQuery = useAdminCities();
  const categoriesQuery = useAdminVehicleCategories();
  const faresQuery = useFareConfigurations(categoryFilter);
  const commissionsQuery = useCommissionConfigurations();

  const createFare = useCreateFareConfiguration();
  const updateFare = useUpdateFareConfiguration();
  const createComm = useCreateCommissionConfiguration();
  const updateComm = useUpdateCommissionConfiguration();

  // Create or Edit Fare Modal
  const [fareOpen, setFareOpen] = React.useState(false);
  const [editingFare, setEditingFare] = React.useState<FareConfiguration | null>(
    null
  );
  const [fareCatSlug, setFareCatSlug] = React.useState("bike");
  const [fareCityId, setFareCityId] = React.useState("");
  const [fareName, setFareName] = React.useState("Standard Bike Fare");
  const [baseInr, setBaseInr] = React.useState("15");
  const [perKmInr, setPerKmInr] = React.useState("7");
  const [perMinInr, setPerMinInr] = React.useState("0");
  const [bookingFeeInr, setBookingFeeInr] = React.useState("0");
  const [minInr, setMinInr] = React.useState("20");
  const [minDistKm, setMinDistKm] = React.useState("0");
  const [waitInr, setWaitInr] = React.useState("1");
  const [cancelInr, setCancelInr] = React.useState("15");
  const [freeWait, setFreeWait] = React.useState("3");
  const [roundingPaise, setRoundingPaise] = React.useState("1");
  const [surgeMult, setSurgeMult] = React.useState("1");

  // Create Commission Modal
  const [commOpen, setCommOpen] = React.useState(false);
  const [commCityId, setCommCityId] = React.useState("");
  const [commRate, setCommRate] = React.useState("15");
  const [minCommInr, setMinCommInr] = React.useState("3");

  const cities = React.useMemo(() => citiesQuery.data ?? [], [citiesQuery.data]);
  const categories = React.useMemo(
    () => categoriesQuery.data ?? [],
    [categoriesQuery.data]
  );
  const cityMap = React.useMemo(
    () => new Map(cities.map((c) => [c.id, c.name])),
    [cities]
  );

  const applyCategoryDefaults = (slug: string) => {
    const cat = categories.find((c) => c.slug === slug);
    const defs = cat?.fare_defaults;
    if (defs) {
      setFareName(
        String(defs.name || `Standard ${cat?.display_name || "Bike"} Fare`)
      );
      setBaseInr(String(((defs.base_fare_paise ?? 1500) / 100).toFixed(2)));
      setPerKmInr(String(((defs.per_km_fare_paise ?? 700) / 100).toFixed(2)));
      setPerMinInr(
        String((((defs.per_minute_fare_paise ?? 0) as number) / 100).toFixed(2))
      );
      setBookingFeeInr(
        String((((defs.booking_fee_paise ?? 0) as number) / 100).toFixed(2))
      );
      setMinInr(String(((defs.minimum_fare_paise ?? 2000) / 100).toFixed(2)));
      setMinDistKm(String(defs.min_distance_km ?? 0));
      setWaitInr(
        String(((defs.waiting_charge_per_min_paise ?? 100) / 100).toFixed(2))
      );
      setCancelInr(
        String(((defs.cancellation_charge_paise ?? 1500) / 100).toFixed(2))
      );
      setFreeWait(String(defs.free_waiting_minutes ?? 3));
      setRoundingPaise(String(defs.rounding_unit_paise ?? 1));
      setSurgeMult(String(defs.surge_multiplier ?? 1));
    }
  };

  const handleOpenCreateFare = () => {
    setEditingFare(null);
    const initialSlug = categoryFilter !== "all" ? categoryFilter : "bike";
    setFareCatSlug(initialSlug);
    setFareCityId("");
    applyCategoryDefaults(initialSlug);
    setFareOpen(true);
  };

  const handleOpenEditFare = (f: FareConfiguration) => {
    setEditingFare(f);
    setFareCatSlug(f.vehicle_category_slug || "bike");
    setFareCityId(f.city_id || "");
    setFareName(f.name);
    setBaseInr(String((f.base_fare_paise / 100).toFixed(2)));
    setPerKmInr(String((f.per_km_fare_paise / 100).toFixed(2)));
    setPerMinInr(String(((f.per_minute_fare_paise ?? 0) / 100).toFixed(2)));
    setBookingFeeInr(String(((f.booking_fee_paise ?? 0) / 100).toFixed(2)));
    setMinInr(String((f.minimum_fare_paise / 100).toFixed(2)));
    setMinDistKm(String(f.min_distance_km ?? 0));
    setWaitInr(String((f.waiting_charge_per_min_paise / 100).toFixed(2)));
    setCancelInr(String((f.cancellation_charge_paise / 100).toFixed(2)));
    setFreeWait(String(f.free_waiting_minutes));
    setRoundingPaise(String(f.rounding_unit_paise ?? 1));
    setSurgeMult(String(f.surge_multiplier ?? 1));
    setFareOpen(true);
  };

  const handleSubmitFare = async (e: React.FormEvent) => {
    e.preventDefault();
    const chosenCat = categories.find((c) => c.slug === fareCatSlug);
    if (editingFare?.id) {
      await updateFare.mutateAsync({
        configId: editingFare.id,
        payload: {
          name: fareName.trim(),
          base_fare_paise: Math.round(Number(baseInr) * 100),
          per_km_fare_paise: Math.round(Number(perKmInr) * 100),
          per_minute_fare_paise: Math.round(Number(perMinInr || 0) * 100),
          booking_fee_paise: Math.round(Number(bookingFeeInr || 0) * 100),
          minimum_fare_paise: Math.round(Number(minInr) * 100),
          min_distance_km: Number(minDistKm || 0),
          waiting_charge_per_min_paise: Math.round(Number(waitInr) * 100),
          cancellation_charge_paise: Math.round(Number(cancelInr) * 100),
          free_waiting_minutes: Math.round(Number(freeWait)),
          rounding_unit_paise: Number(roundingPaise) || 1,
          surge_multiplier: Math.max(1, Number(surgeMult || 1)),
        },
      });
    } else {
      await createFare.mutateAsync({
        city_id: fareCityId || null,
        vehicle_category_id: chosenCat?.id ?? null,
        vehicle_category_slug: fareCatSlug,
        name: fareName.trim(),
        base_fare_paise: Math.round(Number(baseInr) * 100),
        per_km_fare_paise: Math.round(Number(perKmInr) * 100),
        per_minute_fare_paise: Math.round(Number(perMinInr || 0) * 100),
        booking_fee_paise: Math.round(Number(bookingFeeInr || 0) * 100),
        minimum_fare_paise: Math.round(Number(minInr) * 100),
        min_distance_km: Number(minDistKm || 0),
        waiting_charge_per_min_paise: Math.round(Number(waitInr) * 100),
        cancellation_charge_paise: Math.round(Number(cancelInr) * 100),
        free_waiting_minutes: Math.round(Number(freeWait)),
        rounding_unit_paise: Number(roundingPaise) || 1,
        surge_multiplier: Math.max(1, Number(surgeMult || 1)),
        effective_from: new Date().toISOString(),
      });
    }
    setFareOpen(false);
    setEditingFare(null);
  };

  const handleCreateComm = async (e: React.FormEvent) => {
    e.preventDefault();
    await createComm.mutateAsync({
      city_id: commCityId || null,
      commission_rate_percent: Number(commRate),
      minimum_commission_paise: Math.round(Number(minCommInr) * 100),
      effective_from: new Date().toISOString(),
    });
    setCommOpen(false);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Fare &amp; Commission Rules
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Configure independent pricing per vehicle category (Bike,
            E-Rickshaw, Auto) across platform, city, and zone scopes.
          </p>
        </div>

        <Button
          onClick={() =>
            tab === "fares" ? handleOpenCreateFare() : setCommOpen(true)
          }
          leftIcon={<Plus className="h-4 w-4" />}
        >
          {tab === "fares" ? "New Fare Config" : "New Commission Rule"}
        </Button>
      </div>

      <Tabs.Root
        value={tab}
        onValueChange={(v) => setTab(v as "fares" | "commissions")}
      >
        <Tabs.List className="flex gap-2 border-b border-surface-border pb-3">
          <Tabs.Trigger
            value="fares"
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium",
              tab === "fares"
                ? "bg-brand-500 text-white"
                : "bg-surface-primary text-text-secondary hover:bg-surface-tertiary"
            )}
          >
            <IndianRupee className="h-4 w-4" />
            Fare Policies
          </Tabs.Trigger>
          <Tabs.Trigger
            value="commissions"
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium",
              tab === "commissions"
                ? "bg-brand-500 text-white"
                : "bg-surface-primary text-text-secondary hover:bg-surface-tertiary"
            )}
          >
            <Percent className="h-4 w-4" />
            Commission Rules
          </Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="fares" className="pt-5 space-y-4">
          {/* Category Filter Pills */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setCategoryFilter("all")}
              className={cn(
                "rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors",
                categoryFilter === "all"
                  ? "border-brand-500 bg-brand-500 text-white"
                  : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
              )}
            >
              All Categories
            </button>
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategoryFilter(cat.slug)}
                className={cn(
                  "rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors",
                  categoryFilter === cat.slug
                    ? "border-brand-500 bg-brand-500 text-white"
                    : "border-surface-border bg-white text-text-secondary hover:border-brand-300"
                )}
              >
                {cat.display_name}
                {cat.is_coming_soon ? " (Soon)" : ""}
              </button>
            ))}
          </div>

          {faresQuery.isLoading ? (
            <LoadingSpinner label="Loading fare configurations..." />
          ) : faresQuery.isError ? (
            <Card className="border-red-200 bg-red-50/40">
              <CardContent className="flex items-center justify-between p-5 text-sm text-red-900">
                <span className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-status-error" />
                  {extractApiErrorMessage(faresQuery.error)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => faresQuery.refetch()}
                >
                  Retry
                </Button>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                      <tr>
                        <th className="px-5 py-3.5 font-semibold">Name</th>
                        <th className="px-5 py-3.5 font-semibold">Category</th>
                        <th className="px-5 py-3.5 font-semibold">Scope</th>
                        <th className="px-5 py-3.5 font-semibold">Base / km</th>
                        <th className="px-5 py-3.5 font-semibold">Min / Time</th>
                        <th className="px-5 py-3.5 font-semibold">Status</th>
                        <th className="px-5 py-3.5 text-right font-semibold">
                          Actions
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {(faresQuery.data ?? []).map((f) => (
                        <tr key={f.id}>
                          <td className="px-5 py-4">
                            <p className="font-semibold text-text-primary">
                              {f.name}
                            </p>
                            <p className="text-[11px] text-text-muted">
                              v{f.config_version ?? 1}
                              {(f.surge_multiplier ?? 1) > 1
                                ? ` • ${f.surge_multiplier}x surge`
                                : ""}
                            </p>
                          </td>
                          <td className="px-5 py-4">
                            <Badge variant="brand">
                              {f.vehicle_category_name || "Bike"}
                            </Badge>
                          </td>
                          <td className="px-5 py-4 text-text-secondary">
                            {f.zone_id
                              ? "Zone Override"
                              : f.city_id
                              ? cityMap.get(f.city_id) || "City"
                              : "Platform Default"}
                          </td>
                          <td className="px-5 py-4">
                            <span className="font-medium">
                              {formatINR(f.base_fare_paise)}
                            </span>{" "}
                            / {formatINR(f.per_km_fare_paise)}/km
                          </td>
                          <td className="px-5 py-4 text-xs text-text-secondary">
                            Min {formatINR(f.minimum_fare_paise)}
                            {(f.per_minute_fare_paise ?? 0) > 0
                              ? ` • +${formatINR(f.per_minute_fare_paise!)}/min`
                              : ""}
                            {(f.booking_fee_paise ?? 0) > 0
                              ? ` • +${formatINR(f.booking_fee_paise!)} fee`
                              : ""}
                          </td>
                          <td className="px-5 py-4">
                            <Badge variant={f.is_active ? "success" : "default"}>
                              {f.is_active ? "Active" : "Inactive"}
                            </Badge>
                          </td>
                          <td className="px-5 py-4 text-right">
                            {f.id && (
                              <div className="flex items-center justify-end gap-1.5">
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => handleOpenEditFare(f)}
                                  leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                                >
                                  Edit
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  isLoading={updateFare.isPending}
                                  onClick={() =>
                                    updateFare.mutate({
                                      configId: f.id!,
                                      payload: { is_active: !f.is_active },
                                    })
                                  }
                                >
                                  {f.is_active ? "Deactivate" : "Activate"}
                                </Button>
                              </div>
                            )}
                          </td>
                        </tr>
                      ))}
                      {(faresQuery.data ?? []).length === 0 && (
                        <tr>
                          <td
                            colSpan={7}
                            className="px-5 py-10 text-center text-sm text-text-muted"
                          >
                            No fare configurations found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </Tabs.Content>

        <Tabs.Content value="commissions" className="pt-5">
          {commissionsQuery.isLoading ? (
            <LoadingSpinner label="Loading commission rules..." />
          ) : commissionsQuery.isError ? (
            <Card className="border-red-200 bg-red-50/40">
              <CardContent className="flex items-center justify-between p-5 text-sm text-red-900">
                <span className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-status-error" />
                  {extractApiErrorMessage(commissionsQuery.error)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => commissionsQuery.refetch()}
                >
                  Retry
                </Button>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                      <tr>
                        <th className="px-5 py-3.5 font-semibold">Scope</th>
                        <th className="px-5 py-3.5 font-semibold">Rate (%)</th>
                        <th className="px-5 py-3.5 font-semibold">
                          Min Commission
                        </th>
                        <th className="px-5 py-3.5 font-semibold">Status</th>
                        <th className="px-5 py-3.5 text-right font-semibold">
                          Actions
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {(commissionsQuery.data ?? []).map((c) => (
                        <tr key={c.id}>
                          <td className="px-5 py-4 font-semibold text-text-primary">
                            {c.city_id
                              ? cityMap.get(c.city_id) || c.city_id
                              : "Platform Default"}
                          </td>
                          <td className="px-5 py-4 font-bold text-brand-600">
                            {c.commission_rate_percent}%
                          </td>
                          <td className="px-5 py-4">
                            {formatINR(c.minimum_commission_paise)}
                          </td>
                          <td className="px-5 py-4">
                            <Badge variant={c.is_active ? "success" : "default"}>
                              {c.is_active ? "Active" : "Inactive"}
                            </Badge>
                          </td>
                          <td className="px-5 py-4 text-right">
                            {c.id && (
                              <Button
                                size="sm"
                                variant="outline"
                                isLoading={updateComm.isPending}
                                onClick={() =>
                                  updateComm.mutate({
                                    configId: c.id!,
                                    payload: { is_active: !c.is_active },
                                  })
                                }
                              >
                                {c.is_active ? "Deactivate" : "Activate"}
                              </Button>
                            )}
                          </td>
                        </tr>
                      ))}
                      {(commissionsQuery.data ?? []).length === 0 && (
                        <tr>
                          <td
                            colSpan={5}
                            className="px-5 py-10 text-center text-sm text-text-muted"
                          >
                            No commission configurations found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </Tabs.Content>
      </Tabs.Root>

      {/* New / Edit Fare Modal */}
      <Modal
        open={fareOpen}
        onOpenChange={(open) => {
          setFareOpen(open);
          if (!open) setEditingFare(null);
        }}
        title={editingFare ? "Edit Fare Configuration" : "Create Fare Configuration"}
        description="Configure rates in INR. Updating only impacts future bookings (active & past bookings keep their snapshot)."
        className="max-w-xl"
      >
        <form onSubmit={handleSubmitFare} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Vehicle Category
              </label>
              <select
                value={fareCatSlug}
                disabled={Boolean(editingFare)}
                onChange={(e) => {
                  setFareCatSlug(e.target.value);
                  if (!editingFare) applyCategoryDefaults(e.target.value);
                }}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring disabled:opacity-60"
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.slug}>
                    {cat.display_name}
                    {cat.is_coming_soon ? " (Coming Soon)" : ""}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                City Scope (optional)
              </label>
              <select
                value={fareCityId}
                disabled={Boolean(editingFare)}
                onChange={(e) => setFareCityId(e.target.value)}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring disabled:opacity-60"
              >
                <option value="">Platform Default (All Cities)</option>
                {cities.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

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
              value={baseInr}
              onChange={(e) => setBaseInr(e.target.value)}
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
              value={minInr}
              onChange={(e) => setMinInr(e.target.value)}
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
              value={minDistKm}
              onChange={(e) => setMinDistKm(e.target.value)}
            />
            <Input
              label="Wait / min (₹)"
              type="number"
              step="0.5"
              value={waitInr}
              onChange={(e) => setWaitInr(e.target.value)}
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
              value={freeWait}
              onChange={(e) => setFreeWait(e.target.value)}
            />
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Fare Rounding
              </label>
              <select
                value={roundingPaise}
                onChange={(e) => setRoundingPaise(e.target.value)}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="1">Exact Paise (₹0.01)</option>
                <option value="100">Nearest ₹1</option>
                <option value="500">Nearest ₹5</option>
              </select>
            </div>
            <Input
              label="Surge Multiplier"
              type="number"
              step="0.1"
              min={1}
              max={5}
              value={surgeMult}
              onChange={(e) => setSurgeMult(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setFareOpen(false);
                setEditingFare(null);
              }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              isLoading={createFare.isPending || updateFare.isPending}
            >
              {editingFare ? "Update Policy" : "Create Fare Config"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* New Commission Modal */}
      <Modal
        open={commOpen}
        onOpenChange={setCommOpen}
        title="Create Commission Rule"
        description="Set platform fee percentage and minimum commission per ride."
      >
        <form onSubmit={handleCreateComm} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              City Scope (optional)
            </label>
            <select
              value={commCityId}
              onChange={(e) => setCommCityId(e.target.value)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="">Platform Default</option>
              {cities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Commission Rate (%)"
              type="number"
              step="0.5"
              value={commRate}
              onChange={(e) => setCommRate(e.target.value)}
              required
            />
            <Input
              label="Min Commission (₹)"
              type="number"
              step="0.5"
              value={minCommInr}
              onChange={(e) => setMinCommInr(e.target.value)}
              required
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCommOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createComm.isPending}>
              Create Rule
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
