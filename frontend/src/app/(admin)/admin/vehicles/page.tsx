"use client";

import * as React from "react";
import Link from "next/link";
import * as Switch from "@radix-ui/react-switch";
import {
  AlertTriangle,
  CheckCircle2,
  Edit3,
  Globe,
  IndianRupee,
  Lock,
  MapPin,
  Plus,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { VehicleIllustration } from "@/components/shared/VehicleIllustration";
import { extractApiErrorMessage, useAdminCities, useZones } from "@/hooks/useAdmin";
import {
  useAdminVehicleCategories,
  useCategoryAvailabilityRules,
  useCreateVehicleCategory,
  useUpdateVehicleCategory,
  useUpsertCategoryAreaAvailability,
} from "@/hooks/useVehicleCategories";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { cn, formatINR } from "@/lib/utils";
import { VehicleCategory } from "@/types";

export default function AdminVehicleCategoriesPage() {
  const selectedScopeCityId = useAdminScopeStore((s) => s.selectedCityId);
  const [selectedCityId, setSelectedCityId] = React.useState(
    selectedScopeCityId || ""
  );
  const [selectedZoneId, setSelectedZoneId] = React.useState("");

  React.useEffect(() => {
    if (selectedScopeCityId && !selectedCityId) {
      setSelectedCityId(selectedScopeCityId);
    }
  }, [selectedScopeCityId, selectedCityId]);

  const citiesQuery = useAdminCities();
  const zonesQuery = useZones(selectedCityId || null);
  const categoriesQuery = useAdminVehicleCategories(selectedCityId || null);
  const availRulesQuery = useCategoryAvailabilityRules(
    selectedCityId || null,
    null
  );

  const createCat = useCreateVehicleCategory();
  const updateCat = useUpdateVehicleCategory();
  const upsertArea = useUpsertCategoryAreaAvailability();

  const [createOpen, setCreateOpen] = React.useState(false);
  const [newSlug, setNewSlug] = React.useState("");
  const [newName, setNewName] = React.useState("");
  const [newTagline, setNewTagline] = React.useState("");
  const [newDesc, setNewDesc] = React.useState("");
  const [newIcon, setNewIcon] = React.useState("bike");
  const [newCapacity, setNewCapacity] = React.useState("1");
  const [newComingSoon, setNewComingSoon] = React.useState(false);

  const [editTarget, setEditTarget] = React.useState<VehicleCategory | null>(
    null
  );
  const [editDisplayName, setEditDisplayName] = React.useState("");
  const [editTagline, setEditTagline] = React.useState("");
  const [editDesc, setEditDesc] = React.useState("");
  const [editCapacity, setEditCapacity] = React.useState("1");
  const [editSortOrder, setEditSortOrder] = React.useState("1");

  const cities = citiesQuery.data ?? [];
  const categories = categoriesQuery.data ?? [];
  const zones = zonesQuery.data ?? [];
  const rules = availRulesQuery.data ?? [];

  const handleOpenEdit = (cat: VehicleCategory) => {
    setEditTarget(cat);
    setEditDisplayName(cat.display_name);
    setEditTagline(cat.tagline || "");
    setEditDesc(cat.description || "");
    setEditCapacity(String(cat.capacity));
    setEditSortOrder(String(cat.sort_order));
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedSlug = newSlug
      .trim()
      .toLowerCase()
      .replace(/[\s-]+/g, "_");
    await createCat.mutateAsync({
      slug: cleanedSlug,
      name: newName.trim(),
      display_name: newName.trim(),
      tagline: newTagline.trim() || null,
      description: newDesc.trim() || null,
      icon_key: newIcon,
      capacity: Number(newCapacity) || 1,
      is_active: !newComingSoon,
      is_coming_soon: newComingSoon,
      is_booking_enabled: !newComingSoon,
      sort_order: categories.length + 1,
    });
    setCreateOpen(false);
    setNewSlug("");
    setNewName("");
    setNewTagline("");
    setNewDesc("");
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    await updateCat.mutateAsync({
      categoryId: editTarget.id,
      payload: {
        display_name: editDisplayName.trim() || editTarget.display_name,
        name: editDisplayName.trim() || editTarget.name,
        tagline: editTagline.trim() || null,
        description: editDesc.trim() || null,
        capacity: Math.max(1, Number(editCapacity) || 1),
        sort_order: Math.max(0, Number(editSortOrder) || 1),
      },
    });
    setEditTarget(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Vehicle Categories &amp; Service Areas
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Manage ride categories (Bike, E-Rickshaw, Auto — Coming Soon), toggle
            live booking status, and control city/zone availability.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Link href="/admin/fare">
            <Button
              variant="outline"
              size="sm"
              leftIcon={<IndianRupee className="h-4 w-4" />}
            >
              Configure Pricing
            </Button>
          </Link>
          <Button
            size="sm"
            onClick={() => setCreateOpen(true)}
            leftIcon={<Plus className="h-4 w-4" />}
          >
            Add Vehicle Category
          </Button>
        </div>
      </div>

      {categoriesQuery.isLoading ? (
        <LoadingSpinner label="Loading vehicle categories..." />
      ) : categoriesQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex items-center justify-between p-5 text-sm text-red-900">
            <span className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-status-error" />
              {extractApiErrorMessage(categoriesQuery.error)}
            </span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => categoriesQuery.refetch()}
              leftIcon={<RefreshCw className="h-4 w-4" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          {categories.map((cat) => {
            const fare = cat.fare_defaults;
            return (
              <Card
                key={cat.id}
                className={cn(
                  "flex flex-col justify-between transition-shadow hover:shadow-md",
                  cat.is_coming_soon && "border-amber-200 bg-amber-50/20"
                )}
              >
                <CardHeader className="pb-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-surface-secondary">
                        <VehicleIllustration iconKey={cat.icon_key} />
                      </div>
                      <div>
                        <CardTitle className="text-lg">
                          {cat.display_name}
                        </CardTitle>
                        <p className="font-mono text-[11px] text-text-muted">
                          slug: {cat.slug}
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-col items-end gap-1">
                      {cat.is_coming_soon ? (
                        <Badge variant="warning">
                          <Lock className="h-3 w-3" />
                          Coming Soon
                        </Badge>
                      ) : cat.is_active && cat.is_booking_enabled ? (
                        <Badge variant="success">
                          <CheckCircle2 className="h-3 w-3" />
                          Active
                        </Badge>
                      ) : (
                        <Badge variant="default">Paused</Badge>
                      )}
                      <span className="inline-flex items-center gap-1 text-[11px] text-text-muted">
                        <Users className="h-3 w-3" />
                        {cat.capacity}{" "}
                        {cat.capacity === 1 ? "passenger" : "passengers"}
                      </span>
                    </div>
                  </div>
                </CardHeader>

                <CardContent className="space-y-4 text-sm">
                  <p className="text-xs text-text-secondary">
                    {cat.description || cat.tagline || "Configurable fleet category"}
                  </p>

                  {fare && (
                    <div className="grid grid-cols-3 gap-2 rounded-xl bg-surface-secondary p-3 text-center text-xs">
                      <div>
                        <p className="text-[10px] text-text-muted">Base</p>
                        <p className="font-bold text-text-primary">
                          {formatINR(fare.base_fare_paise ?? 0)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-text-muted">Per km</p>
                        <p className="font-bold text-text-primary">
                          {formatINR(fare.per_km_fare_paise ?? 0)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-text-muted">Min Fare</p>
                        <p className="font-bold text-text-primary">
                          {formatINR(fare.minimum_fare_paise ?? 0)}
                        </p>
                      </div>
                    </div>
                  )}

                  <div className="space-y-2 border-t border-surface-border pt-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-text-primary">
                        Publicly Active &amp; Bookable
                      </span>
                      <Switch.Root
                        checked={cat.is_active && !cat.is_coming_soon}
                        disabled={updateCat.isPending}
                        onCheckedChange={(checked) =>
                          updateCat.mutate({
                            categoryId: cat.id,
                            payload: {
                              is_active: checked,
                              is_coming_soon: checked ? false : cat.is_coming_soon,
                              is_booking_enabled: checked,
                            },
                          })
                        }
                        aria-label={`Toggle ${cat.display_name} active`}
                        className={cn(
                          "relative h-5 w-9 cursor-pointer rounded-full transition-colors",
                          cat.is_active && !cat.is_coming_soon
                            ? "bg-status-success"
                            : "bg-slate-300"
                        )}
                      >
                        <Switch.Thumb
                          className={cn(
                            "block h-3.5 w-3.5 rounded-full bg-white transition-transform",
                            cat.is_active && !cat.is_coming_soon
                              ? "translate-x-5"
                              : "translate-x-1"
                          )}
                        />
                      </Switch.Root>
                    </div>

                    <div className="flex items-center justify-between">
                      <span className="font-medium text-text-primary">
                        Coming Soon Mode
                      </span>
                      <Switch.Root
                        checked={cat.is_coming_soon}
                        disabled={updateCat.isPending}
                        onCheckedChange={(checked) =>
                          updateCat.mutate({
                            categoryId: cat.id,
                            payload: {
                              is_coming_soon: checked,
                              is_active: !checked,
                              is_booking_enabled: !checked,
                            },
                          })
                        }
                        aria-label={`Toggle ${cat.display_name} coming soon`}
                        className={cn(
                          "relative h-5 w-9 cursor-pointer rounded-full transition-colors",
                          cat.is_coming_soon ? "bg-amber-500" : "bg-slate-300"
                        )}
                      >
                        <Switch.Thumb
                          className={cn(
                            "block h-3.5 w-3.5 rounded-full bg-white transition-transform",
                            cat.is_coming_soon
                              ? "translate-x-5"
                              : "translate-x-1"
                          )}
                        />
                      </Switch.Root>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleOpenEdit(cat)}
                      leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                    >
                      Edit Info
                    </Button>
                    <Link href="/admin/fare">
                      <Button
                        size="sm"
                        variant="ghost"
                        leftIcon={<IndianRupee className="h-3.5 w-3.5" />}
                      >
                        Edit Rates →
                      </Button>
                    </Link>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* City / Zone Availability Control */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Globe className="h-4 w-4 text-brand-500" />
            City &amp; Zone Category Availability
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-text-secondary">
                Select City
              </label>
              <select
                value={selectedCityId}
                onChange={(e) => {
                  setSelectedCityId(e.target.value);
                  setSelectedZoneId("");
                }}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="">Choose a city to manage...</option>
                {cities.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.state})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-text-secondary">
                Zone Override (Optional)
              </label>
              <select
                value={selectedZoneId}
                onChange={(e) => setSelectedZoneId(e.target.value)}
                disabled={!selectedCityId}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring disabled:opacity-60"
              >
                <option value="">Entire City (Default)</option>
                {zones.map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.name} ({z.zone_type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedCityId ? (
            <div className="grid gap-3 sm:grid-cols-3">
              {categories.map((cat) => {
                const matchingRule = rules.find(
                  (r) =>
                    r.vehicle_category_id === cat.id &&
                    r.city_id === selectedCityId &&
                    (selectedZoneId
                      ? r.zone_id === selectedZoneId
                      : r.zone_id === null)
                );
                const effectiveAvailable = matchingRule
                  ? matchingRule.is_available
                  : cat.is_active && !cat.is_coming_soon;

                return (
                  <div
                    key={cat.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-surface-border bg-surface-secondary/40 p-3.5"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <MapPin className="h-4 w-4 shrink-0 text-brand-500" />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-bold text-text-primary">
                          {cat.display_name}
                        </p>
                        <p className="text-[11px] text-text-muted">
                          {cat.is_coming_soon
                            ? "Globally Coming Soon"
                            : matchingRule
                            ? matchingRule.is_available
                              ? "Explicitly Enabled"
                              : "Explicitly Paused"
                            : "Inherited Active"}
                        </p>
                      </div>
                    </div>

                    <Button
                      size="sm"
                      variant={effectiveAvailable ? "outline" : "primary"}
                      disabled={cat.is_coming_soon || upsertArea.isPending}
                      onClick={() =>
                        upsertArea.mutate({
                          categoryId: cat.id,
                          payload: {
                            city_id: selectedCityId,
                            zone_id: selectedZoneId || null,
                            is_available: !effectiveAvailable,
                          },
                        })
                      }
                    >
                      {effectiveAvailable ? "Pause Here" : "Enable Here"}
                    </Button>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-xs text-text-muted">
              Select a city above to configure city-wide or zone-level category
              overrides (e.g., enabling E-Rickshaw in specific campus/metro zones).
            </p>
          )}
        </CardContent>
      </Card>

      {/* Create Category Modal */}
      <Modal
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Add New Vehicle Category"
        description="Configure a new transport tier dynamically without code changes."
      >
        <form onSubmit={handleCreateCategory} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Display Name"
              placeholder="e.g. Reisen Cab Mini"
              value={newName}
              onChange={(e) => {
                setNewName(e.target.value);
                if (!newSlug) {
                  setNewSlug(
                    e.target.value
                      .toLowerCase()
                      .replace(/[^a-z0-9]+/g, "_")
                      .replace(/^_|_$/g, "")
                  );
                }
              }}
              required
            />
            <Input
              label="Slug Identifier"
              placeholder="e.g. cab_mini"
              value={newSlug}
              onChange={(e) => setNewSlug(e.target.value)}
              required
            />
          </div>
          <Input
            label="Short Tagline"
            placeholder="Comfortable AC rides"
            value={newTagline}
            onChange={(e) => setNewTagline(e.target.value)}
          />
          <Input
            label="Description"
            placeholder="Describe capacity and ideal trip length..."
            value={newDesc}
            onChange={(e) => setNewDesc(e.target.value)}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Illustration Style
              </label>
              <select
                value={newIcon}
                onChange={(e) => setNewIcon(e.target.value)}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="bike">Two-Wheeler / Bike</option>
                <option value="e_rickshaw">Electric 3-Wheeler / E-Rickshaw</option>
                <option value="auto">Three-Wheeler Auto</option>
              </select>
            </div>
            <Input
              label="Passenger Capacity"
              type="number"
              min={1}
              max={12}
              value={newCapacity}
              onChange={(e) => setNewCapacity(e.target.value)}
              required
            />
          </div>
          <label className="flex items-center gap-2 text-sm text-text-primary">
            <input
              type="checkbox"
              checked={newComingSoon}
              onChange={(e) => setNewComingSoon(e.target.checked)}
              className="h-4 w-4 accent-brand-500"
            />
            Launch in Coming Soon mode initially
          </label>
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCreateOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createCat.isPending}>
              Create Category
            </Button>
          </div>
        </form>
      </Modal>

      {/* Edit Category Modal */}
      <Modal
        open={!!editTarget}
        onOpenChange={(open) => !open && setEditTarget(null)}
        title={`Edit ${editTarget?.display_name || "Category"}`}
      >
        <form onSubmit={handleSaveEdit} className="space-y-4">
          <Input
            label="Display Name"
            value={editDisplayName}
            onChange={(e) => setEditDisplayName(e.target.value)}
            required
          />
          <Input
            label="Short Tagline"
            value={editTagline}
            onChange={(e) => setEditTagline(e.target.value)}
          />
          <Input
            label="Description"
            value={editDesc}
            onChange={(e) => setEditDesc(e.target.value)}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Passenger Capacity"
              type="number"
              min={1}
              max={12}
              value={editCapacity}
              onChange={(e) => setEditCapacity(e.target.value)}
            />
            <Input
              label="Display Order"
              type="number"
              min={0}
              value={editSortOrder}
              onChange={(e) => setEditSortOrder(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={updateCat.isPending}>
              Save Changes
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
