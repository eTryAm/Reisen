"use client";

import * as React from "react";
import {
  AlertTriangle,
  Building2,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { CityWorkspace } from "@/components/admin/CityWorkspace";
import {
  extractApiErrorMessage,
  useAdminCities,
  useCreateCity,
  useLaunchPresetCities,
  useQuickLaunchCity,
} from "@/hooks/useAdmin";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { cn } from "@/lib/utils";

const QUICK_INDIA_CITIES = [
  { name: "Delhi NCR", state: "Delhi", radius: 45 },
  { name: "Mumbai", state: "Maharashtra", radius: 40 },
  { name: "Hyderabad", state: "Telangana", radius: 35 },
  { name: "Pune", state: "Maharashtra", radius: 30 },
  { name: "Jaipur", state: "Rajasthan", radius: 30 },
  { name: "Lucknow", state: "Uttar Pradesh", radius: 30 },
  { name: "Kanpur", state: "Uttar Pradesh", radius: 25 },
  { name: "Indore", state: "Madhya Pradesh", radius: 25 },
];

export default function AdminCitiesPage() {
  const { data: cities, isLoading, isError, error, refetch } = useAdminCities();
  const createCity = useCreateCity();
  const quickLaunch = useQuickLaunchCity();
  const launchPresets = useLaunchPresetCities();
  const selectedCityId = useAdminScopeStore((s) => s.selectedCityId);

  const [search, setSearch] = React.useState("");
  const [activeCityId, setActiveCityId] = React.useState<string | null>(null);
  const [addOpen, setAddOpen] = React.useState(false);
  const [quickOpen, setQuickOpen] = React.useState(false);

  // Quick Launch City form state
  const [quickName, setQuickName] = React.useState("");
  const [quickState, setQuickState] = React.useState("");
  const [quickRadius, setQuickRadius] = React.useState("35");

  // Add City form state
  const [name, setName] = React.useState("");
  const [stateName, setStateName] = React.useState("");
  const [slug, setSlug] = React.useState("");
  const [timezone, setTimezone] = React.useState("Asia/Kolkata");
  const [startHour, setStartHour] = React.useState("06:00");
  const [endHour, setEndHour] = React.useState("23:00");

  const filteredCities = React.useMemo(() => {
    const list = cities ?? [];
    return list.filter((c) => {
      if (selectedCityId && c.id !== selectedCityId) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return (
          c.name.toLowerCase().includes(q) ||
          c.state.toLowerCase().includes(q) ||
          c.slug.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [cities, selectedCityId, search]);

  const activeCity = React.useMemo(
    () => (cities ?? []).find((c) => c.id === activeCityId) ?? null,
    [cities, activeCityId]
  );

  const handleCreateCity = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !stateName.trim() || !slug.trim()) return;
    const created = await createCity.mutateAsync({
      name: name.trim(),
      state: stateName.trim(),
      slug: slug.trim().toLowerCase(),
      timezone: timezone.trim() || "Asia/Kolkata",
      operating_hours_start: startHour || null,
      operating_hours_end: endHour || null,
    });
    setAddOpen(false);
    setName("");
    setStateName("");
    setSlug("");
    setActiveCityId(created.id);
  };

  const handleQuickLaunchCity = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickName.trim() || !quickState.trim()) return;
    const launched = await quickLaunch.mutateAsync({
      name: quickName.trim(),
      state: quickState.trim(),
      radius_km: Number(quickRadius) || 35,
    });
    setQuickOpen(false);
    setQuickName("");
    setQuickState("");
    setQuickRadius("35");
    setActiveCityId(launched.id);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            City &amp; Compliance Control Center
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Manage launch cities, regulatory compliance gates, operational
            authorization, zones, pricing, and city admins.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            variant="outline"
            onClick={() => launchPresets.mutate()}
            isLoading={launchPresets.isPending}
          >
            Launch India Hubs
          </Button>
          <Button
            onClick={() => setQuickOpen(true)}
            leftIcon={<Plus className="h-4 w-4" />}
          >
            Quick Launch City
          </Button>
          <Button
            variant="secondary"
            onClick={() => setAddOpen(true)}
          >
            Add Manual
          </Button>
        </div>
      </div>

      {/* Search Bar */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="w-full sm:max-w-sm">
            <Input
              placeholder="Search cities by name, state, or slug..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              leftIcon={<Search className="h-4 w-4" />}
            />
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => refetch()}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Refresh
          </Button>
        </CardContent>
      </Card>

      {/* Cities Table */}
      {isLoading ? (
        <Card>
          <CardContent className="py-12">
            <LoadingSpinner label="Loading cities from backend..." />
          </CardContent>
        </Card>
      ) : isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
            <AlertTriangle className="h-8 w-8 text-status-error" />
            <div className="space-y-1">
              <h2 className="text-base font-semibold text-text-primary">
                Failed to load cities
              </h2>
              <p className="max-w-md text-sm text-text-secondary">
                {extractApiErrorMessage(
                  error,
                  "Check that the backend API is running and you are signed in as an admin."
                )}
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => refetch()}
              leftIcon={<RefreshCw className="h-4 w-4" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : filteredCities.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-6 w-6" />}
          title="No cities found"
          description="Add your first city to begin compliance verification and zone mapping."
          actionLabel="Add City"
          onAction={() => setAddOpen(true)}
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-5 py-3.5 font-semibold">City</th>
                    <th className="px-5 py-3.5 font-semibold">Status</th>
                    <th className="px-5 py-3.5 font-semibold">Authorization</th>
                    <th className="px-5 py-3.5 font-semibold">Compliance</th>
                    <th className="px-5 py-3.5 font-semibold">Zones</th>
                    <th className="px-5 py-3.5 font-semibold">Captains</th>
                    <th className="px-5 py-3.5 font-semibold">Operating Hours</th>
                    <th className="px-5 py-3.5 text-right font-semibold">
                      Workspace
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {filteredCities.map((city) => {
                    const summary = city.compliance_summary;
                    const reqTotal = summary?.required_total ?? 7;
                    const reqDone = summary?.required_compliant ?? 0;
                    const pct =
                      reqTotal > 0 ? Math.round((reqDone / reqTotal) * 100) : 0;
                    const isSelected = city.id === activeCityId;

                    return (
                      <tr
                        key={city.id}
                        onClick={() => setActiveCityId(city.id)}
                        className={cn(
                          "cursor-pointer transition-colors hover:bg-brand-50/30",
                          isSelected && "bg-brand-50/50"
                        )}
                      >
                        <td className="px-5 py-4">
                          <p className="font-semibold text-text-primary">
                            {city.name}
                          </p>
                          <p className="text-xs text-text-secondary">
                            {city.state} •{" "}
                            <span className="font-mono">{city.slug}</span>
                          </p>
                        </td>
                        <td className="px-5 py-4">
                          <Badge variant={city.is_active ? "success" : "default"}>
                            {city.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </td>
                        <td className="px-5 py-4">
                          <Badge
                            variant={
                              city.is_operationally_authorized
                                ? "info"
                                : "warning"
                            }
                          >
                            {city.is_operationally_authorized
                              ? "Authorized"
                              : "Pending Authorization"}
                          </Badge>
                        </td>
                        <td className="px-5 py-4">
                          <div className="w-32 space-y-1">
                            <div className="flex items-center justify-between text-xs font-medium">
                              <span>
                                {reqDone}/{reqTotal}
                              </span>
                              {(summary?.expired_count ?? 0) > 0 && (
                                <span className="text-status-error">
                                  {summary?.expired_count} exp
                                </span>
                              )}
                            </div>
                            <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-tertiary">
                              <div
                                className={cn(
                                  "h-full rounded-full transition-all",
                                  pct === 100
                                    ? "bg-status-success"
                                    : "bg-brand-500"
                                )}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                          </div>
                        </td>
                        <td className="px-5 py-4 font-medium">
                          {city.zones_count ?? 0}
                        </td>
                        <td className="px-5 py-4 font-medium">
                          {city.captains_count ?? 0}
                        </td>
                        <td className="px-5 py-4 text-xs text-text-secondary">
                          {city.operating_hours_start &&
                          city.operating_hours_end
                            ? `${city.operating_hours_start} – ${city.operating_hours_end}`
                            : "24/7"}
                        </td>
                        <td className="px-5 py-4 text-right">
                          <Button
                            size="sm"
                            variant={isSelected ? "primary" : "outline"}
                            onClick={(e) => {
                              e.stopPropagation();
                              setActiveCityId(city.id);
                            }}
                          >
                            {isSelected ? "Managing" : "Manage"}
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Selected City 5-Tab Workspace */}
      {activeCity && (
        <CityWorkspace
          city={activeCity}
          onClose={() => setActiveCityId(null)}
        />
      )}

      {/* Add City Modal */}
      <Modal
        open={addOpen}
        onOpenChange={setAddOpen}
        title="Add New City"
        description="Configure a new city before onboarding captains and zones."
      >
        <form onSubmit={handleCreateCity} className="space-y-4">
          <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
            <span>
              <strong>Compliance Gate:</strong> Newly created cities always
              start <strong>Inactive</strong> and{" "}
              <strong>Unauthorized</strong> until all 7 required regulatory
              compliance checks are verified.
            </span>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="City Name"
              placeholder="Chennai"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setSlug(
                  e.target.value
                    .toLowerCase()
                    .replace(/[^a-z0-9]+/g, "-")
                    .replace(/(^-|-$)/g, "")
                );
              }}
              required
            />
            <Input
              label="State"
              placeholder="Tamil Nadu"
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
              required
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Slug"
              placeholder="chennai"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              required
            />
            <Input
              label="Timezone"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              required
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Operating Hours Start"
              type="time"
              value={startHour}
              onChange={(e) => setStartHour(e.target.value)}
            />
            <Input
              label="Operating Hours End"
              type="time"
              value={endHour}
              onChange={(e) => setEndHour(e.target.value)}
            />
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setAddOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createCity.isPending}>
              Create City
            </Button>
          </div>
        </form>
      </Modal>

      {/* One-Click Quick Launch Modal */}
      <Modal
        open={quickOpen}
        onOpenChange={setQuickOpen}
        title="Quick Launch Operating City"
        description="Creates or activates any Indian city with full metro-wide coverage (no manual polygon drawing needed) and default bike fares."
      >
        <form onSubmit={handleQuickLaunchCity} className="space-y-4">
          <div className="space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
              Popular Non-Bengaluru Cities
            </p>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_INDIA_CITIES.map((preset) => (
                <button
                  key={preset.name}
                  type="button"
                  onClick={() => {
                    setQuickName(preset.name);
                    setQuickState(preset.state);
                    setQuickRadius(String(preset.radius));
                  }}
                  className="rounded-full border border-surface-border bg-surface-secondary px-2.5 py-1 text-xs font-medium text-text-primary hover:border-brand-400 hover:bg-brand-50"
                >
                  {preset.name}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="City Name"
              placeholder="Lucknow"
              value={quickName}
              onChange={(e) => setQuickName(e.target.value)}
              required
            />
            <Input
              label="State"
              placeholder="Uttar Pradesh"
              value={quickState}
              onChange={(e) => setQuickState(e.target.value)}
              required
            />
          </div>

          <Input
            label="City-Wide Coverage Radius (km)"
            type="number"
            min={5}
            max={80}
            value={quickRadius}
            onChange={(e) => setQuickRadius(e.target.value)}
            required
          />

          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setQuickOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={quickLaunch.isPending}>
              Launch City Live
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
