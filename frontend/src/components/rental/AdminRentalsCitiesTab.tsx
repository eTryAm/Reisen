"use client";

import * as React from "react";
import Link from "next/link";
import { Building2, CheckCircle2, ExternalLink, MapPin, Plus, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  useAdminCities,
  useLaunchPresetCities,
  useQuickApproveCompliance,
  useQuickLaunchCity,
} from "@/hooks/useAdmin";
import { useRentalCities } from "@/hooks/useRentals";

export function AdminRentalsCitiesTab() {
  const { data: allCities = [], isLoading: adminLoading } = useAdminCities();
  const { data: liveRentalCities = [] } = useRentalCities();
  const quickLaunch = useQuickLaunchCity();
  const launchPresets = useLaunchPresetCities();
  const quickApprove = useQuickApproveCompliance();

  const [cityName, setCityName] = React.useState("");
  const [stateName, setStateName] = React.useState("");
  const [radiusKm, setRadiusKm] = React.useState("35");

  const vehicleCountByCityId = React.useMemo(() => {
    const map: Record<string, number> = {};
    liveRentalCities.forEach((c) => {
      map[c.id] = c.published_vehicles_count;
    });
    return map;
  }, [liveRentalCities]);

  const handleQuickAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cityName.trim() || !stateName.trim()) return;
    await quickLaunch.mutateAsync({
      name: cityName.trim(),
      state: stateName.trim(),
      radius_km: Number(radiusKm) || 35,
    });
    setCityName("");
    setStateName("");
    setRadiusKm("35");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-text-primary flex items-center gap-2">
            <MapPin className="h-5 w-5 text-brand-500" />
            Operational Cities for Rent a Car Partners
          </h2>
          <p className="text-xs text-text-secondary">
            Only <strong>Active</strong> &amp; <strong>Authorized</strong> cities appear in Partner
            Onboarding (<code>/provider/apply</code>) and Rent a Car search (<code>/cars</code>).
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => launchPresets.mutate()}
            isLoading={launchPresets.isPending}
          >
            Launch India Hubs
          </Button>
          <Link
            href="/admin/cities"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-surface-border bg-surface-primary px-3 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
          >
            Full City &amp; Compliance Console
            <ExternalLink className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* Add & Authorize New Operational City directly from Rent a Car */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Plus className="h-4 w-4 text-brand-500" />
            Add &amp; Launch Operational City
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={handleQuickAdd}
            className="grid grid-cols-1 gap-3 sm:grid-cols-12 sm:items-end"
          >
            <div className="sm:col-span-4">
              <Input
                label="City Name"
                placeholder="e.g. Gorakhpur, Lucknow, Jaipur"
                required
                value={cityName}
                onChange={(e) => setCityName(e.target.value)}
              />
            </div>
            <div className="sm:col-span-4">
              <Input
                label="State"
                placeholder="e.g. Uttar Pradesh"
                required
                value={stateName}
                onChange={(e) => setStateName(e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <Input
                label="Radius (km)"
                type="number"
                min={5}
                max={80}
                required
                value={radiusKm}
                onChange={(e) => setRadiusKm(e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" className="w-full" isLoading={quickLaunch.isPending}>
                Launch City Live
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* City Availability Table */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {adminLoading ? (
          <Card>
            <CardContent className="py-6 text-sm text-text-muted">Loading cities...</CardContent>
          </Card>
        ) : allCities.length === 0 ? (
          <Card className="sm:col-span-2 lg:col-span-3">
            <CardContent className="py-8 text-center text-sm text-text-muted">
              No cities configured yet. Add a city above or click Launch India Hubs.
            </CardContent>
          </Card>
        ) : (
          allCities.map((c) => {
            const isSelectable = c.is_active && c.is_operationally_authorized;
            const liveCount = vehicleCountByCityId[c.id] ?? 0;
            return (
              <Card key={c.id}>
                <CardContent className="p-4 flex flex-col justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-bold text-text-primary flex items-center gap-1.5">
                        <Building2 className="h-4 w-4 text-brand-500 shrink-0" />
                        {c.name}, {c.state}
                      </p>
                      <Badge variant={isSelectable ? "success" : "warning"}>
                        {isSelectable ? "Live in Rentals" : "Needs Authorization"}
                      </Badge>
                    </div>
                    <p className="text-xs text-text-muted">
                      Slug: <code>{c.slug}</code> · Published rental cars: {liveCount}
                    </p>
                  </div>

                  {!isSelectable ? (
                    <Button
                      size="sm"
                      variant="outline"
                      leftIcon={<ShieldCheck className="h-3.5 w-3.5" />}
                      isLoading={quickApprove.isPending}
                      onClick={() => quickApprove.mutate(c.id)}
                    >
                      Authorize &amp; Activate Now
                    </Button>
                  ) : (
                    <p className="text-xs font-medium text-emerald-700 flex items-center gap-1">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Selectable by partners &amp; customers
                    </p>
                  )}
                </CardContent>
              </Card>
            );
          })
        )}
      </div>
    </div>
  );
}
