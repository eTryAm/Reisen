"use client";

import * as React from "react";
import * as Tabs from "@radix-ui/react-tabs";
import { AlertTriangle, IndianRupee, Percent, Plus } from "lucide-react";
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
import { cn, formatINR } from "@/lib/utils";

export default function AdminFarePage() {
  const [tab, setTab] = React.useState<"fares" | "commissions">("fares");
  const citiesQuery = useAdminCities();
  const faresQuery = useFareConfigurations();
  const commissionsQuery = useCommissionConfigurations();

  const createFare = useCreateFareConfiguration();
  const updateFare = useUpdateFareConfiguration();
  const createComm = useCreateCommissionConfiguration();
  const updateComm = useUpdateCommissionConfiguration();

  // Create Fare Modal
  const [fareOpen, setFareOpen] = React.useState(false);
  const [fareCityId, setFareCityId] = React.useState("");
  const [fareName, setFareName] = React.useState("Standard Bike Fare");
  const [baseInr, setBaseInr] = React.useState("15");
  const [perKmInr, setPerKmInr] = React.useState("7");
  const [minInr, setMinInr] = React.useState("20");
  const [waitInr, setWaitInr] = React.useState("1");
  const [cancelInr, setCancelInr] = React.useState("15");
  const [freeWait, setFreeWait] = React.useState("3");

  // Create Commission Modal
  const [commOpen, setCommOpen] = React.useState(false);
  const [commCityId, setCommCityId] = React.useState("");
  const [commRate, setCommRate] = React.useState("15");
  const [minCommInr, setMinCommInr] = React.useState("3");

  const cities = React.useMemo(() => citiesQuery.data ?? [], [citiesQuery.data]);
  const cityMap = React.useMemo(
    () => new Map(cities.map((c) => [c.id, c.name])),
    [cities]
  );

  const handleCreateFare = async (e: React.FormEvent) => {
    e.preventDefault();
    await createFare.mutateAsync({
      city_id: fareCityId || null,
      name: fareName.trim(),
      base_fare_paise: Math.round(Number(baseInr) * 100),
      per_km_fare_paise: Math.round(Number(perKmInr) * 100),
      minimum_fare_paise: Math.round(Number(minInr) * 100),
      waiting_charge_per_min_paise: Math.round(Number(waitInr) * 100),
      cancellation_charge_paise: Math.round(Number(cancelInr) * 100),
      free_waiting_minutes: Math.round(Number(freeWait)),
      effective_from: new Date().toISOString(),
    });
    setFareOpen(false);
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
            Manage platform-wide, city-level, and zone-level bike ride pricing
            and commission rates.
          </p>
        </div>

        <Button
          onClick={() =>
            tab === "fares" ? setFareOpen(true) : setCommOpen(true)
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

        <Tabs.Content value="fares" className="pt-5">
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
                        <th className="px-5 py-3.5 font-semibold">Scope</th>
                        <th className="px-5 py-3.5 font-semibold">Base</th>
                        <th className="px-5 py-3.5 font-semibold">Per km</th>
                        <th className="px-5 py-3.5 font-semibold">Min Fare</th>
                        <th className="px-5 py-3.5 font-semibold">Status</th>
                        <th className="px-5 py-3.5 text-right font-semibold">
                          Actions
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {(faresQuery.data ?? []).map((f) => (
                        <tr key={f.id}>
                          <td className="px-5 py-4 font-semibold text-text-primary">
                            {f.name}
                          </td>
                          <td className="px-5 py-4 text-text-secondary">
                            {f.zone_id
                              ? "Zone Override"
                              : f.city_id
                              ? cityMap.get(f.city_id) || "City"
                              : "Platform Default"}
                          </td>
                          <td className="px-5 py-4">
                            {formatINR(f.base_fare_paise)}
                          </td>
                          <td className="px-5 py-4">
                            {formatINR(f.per_km_fare_paise)}
                          </td>
                          <td className="px-5 py-4">
                            {formatINR(f.minimum_fare_paise)}
                          </td>
                          <td className="px-5 py-4">
                            <Badge variant={f.is_active ? "success" : "default"}>
                              {f.is_active ? "Active" : "Inactive"}
                            </Badge>
                          </td>
                          <td className="px-5 py-4 text-right">
                            {f.id && (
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

      {/* New Fare Modal */}
      <Modal
        open={fareOpen}
        onOpenChange={setFareOpen}
        title="Create Fare Configuration"
        description="Enter amounts in INR (automatically converted to paise)."
      >
        <form onSubmit={handleCreateFare} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              City Scope (optional)
            </label>
            <select
              value={fareCityId}
              onChange={(e) => setFareCityId(e.target.value)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="">Platform Default (All Cities)</option>
              {cities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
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
          </div>
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setFareOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createFare.isPending}>
              Create Fare Config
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
