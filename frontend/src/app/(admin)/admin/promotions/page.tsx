"use client";

import * as React from "react";
import { AlertTriangle, Plus, Tag } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { extractApiErrorMessage, useAdminCities } from "@/hooks/useAdmin";
import {
  useAdminPromotions,
  useCreatePromotion,
  useUpdatePromotion,
} from "@/hooks/usePlatform";
import { formatINR } from "@/lib/utils";

export default function AdminPromotionsPage() {
  const citiesQuery = useAdminCities();
  const promosQuery = useAdminPromotions();
  const createPromo = useCreatePromotion();
  const updatePromo = useUpdatePromotion();

  const [createOpen, setCreateOpen] = React.useState(false);
  const [code, setCode] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [discountType, setDiscountType] = React.useState<
    "fixed" | "percentage"
  >("percentage");
  const [valueInput, setValueInput] = React.useState("20");
  const [minFareInr, setMinFareInr] = React.useState("30");
  const [maxDiscInr, setMaxDiscInr] = React.useState("25");
  const [usageLimit, setUsageLimit] = React.useState("100");
  const [cityId, setCityId] = React.useState("");
  const [daysValid, setDaysValid] = React.useState("30");

  const cities = React.useMemo(() => citiesQuery.data ?? [], [citiesQuery.data]);
  const cityMap = React.useMemo(
    () => new Map(cities.map((c) => [c.id, c.name])),
    [cities]
  );

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!code.trim()) return;
    const now = new Date();
    const end = new Date(
      now.getTime() + Math.max(1, Number(daysValid || 30)) * 86400000
    );

    await createPromo.mutateAsync({
      code: code.trim().toUpperCase(),
      description: description.trim() || null,
      discount_type: discountType,
      discount_value_paise:
        discountType === "fixed" ? Math.round(Number(valueInput) * 100) : null,
      discount_percent:
        discountType === "percentage" ? Number(valueInput) : null,
      minimum_fare_paise: Math.round(Number(minFareInr || 0) * 100),
      maximum_discount_paise: maxDiscInr.trim()
        ? Math.round(Number(maxDiscInr) * 100)
        : null,
      start_at: now.toISOString(),
      end_at: end.toISOString(),
      usage_limit: usageLimit.trim() ? Number(usageLimit) : null,
      city_id: cityId || null,
      is_active: true,
    });
    setCreateOpen(false);
    setCode("");
    setDescription("");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Promotions &amp; Promo Codes
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Create fixed or percentage discount codes with minimum fare and
            city constraints.
          </p>
        </div>

        <Button
          onClick={() => setCreateOpen(true)}
          leftIcon={<Plus className="h-4 w-4" />}
        >
          Create Promo Code
        </Button>
      </div>

      {promosQuery.isLoading ? (
        <LoadingSpinner label="Loading promotions..." />
      ) : promosQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex items-center justify-between p-5 text-sm text-red-900">
            <span className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-status-error" />
              {extractApiErrorMessage(promosQuery.error)}
            </span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => promosQuery.refetch()}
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
                    <th className="px-5 py-3.5 font-semibold">Code</th>
                    <th className="px-5 py-3.5 font-semibold">Discount</th>
                    <th className="px-5 py-3.5 font-semibold">Min Fare</th>
                    <th className="px-5 py-3.5 font-semibold">City Scope</th>
                    <th className="px-5 py-3.5 font-semibold">Usage</th>
                    <th className="px-5 py-3.5 font-semibold">Status</th>
                    <th className="px-5 py-3.5 text-right font-semibold">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {(promosQuery.data ?? []).map((p) => (
                    <tr key={p.id}>
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-2">
                          <Tag className="h-3.5 w-3.5 text-brand-500" />
                          <span className="font-mono font-bold text-text-primary">
                            {p.code}
                          </span>
                        </div>
                        {p.description && (
                          <p className="mt-0.5 text-xs text-text-muted">
                            {p.description}
                          </p>
                        )}
                      </td>
                      <td className="px-5 py-4 font-semibold text-brand-600">
                        {p.discount_type === "percentage"
                          ? `${p.discount_percent ?? 0}%`
                          : formatINR(p.discount_value_paise ?? 0)}
                        {p.maximum_discount_paise && (
                          <span className="block text-xs font-normal text-text-muted">
                            Up to {formatINR(p.maximum_discount_paise)}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-4">
                        {formatINR(p.minimum_fare_paise)}
                      </td>
                      <td className="px-5 py-4 text-text-secondary">
                        {p.city_id
                          ? cityMap.get(p.city_id) || "City"
                          : "All Cities"}
                      </td>
                      <td className="px-5 py-4 text-xs text-text-secondary">
                        {p.usage_count}
                        {p.usage_limit ? ` / ${p.usage_limit}` : " (unlimited)"}
                      </td>
                      <td className="px-5 py-4">
                        <Badge variant={p.is_active ? "success" : "default"}>
                          {p.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                      <td className="px-5 py-4 text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          isLoading={updatePromo.isPending}
                          onClick={() =>
                            updatePromo.mutate({
                              promoId: p.id,
                              payload: { is_active: !p.is_active },
                            })
                          }
                        >
                          {p.is_active ? "Pause" : "Activate"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                  {(promosQuery.data ?? []).length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-5 py-10 text-center text-sm text-text-muted"
                      >
                        No promotions configured yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      <Modal
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Create Promo Code"
        description="Configure discount rules and validity period."
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Promo Code"
              placeholder="REISEN25"
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              required
            />
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                Discount Type
              </label>
              <select
                value={discountType}
                onChange={(e) =>
                  setDiscountType(e.target.value as "fixed" | "percentage")
                }
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="percentage">Percentage (%)</option>
                <option value="fixed">Fixed Amount (₹)</option>
              </select>
            </div>
          </div>

          <Input
            label="Description"
            placeholder="20% off on your next bike ride"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={discountType === "percentage" ? "Percent (%)" : "Amount (₹)"}
              type="number"
              value={valueInput}
              onChange={(e) => setValueInput(e.target.value)}
              required
            />
            <Input
              label="Min Fare (₹)"
              type="number"
              value={minFareInr}
              onChange={(e) => setMinFareInr(e.target.value)}
              required
            />
            <Input
              label="Max Cap (₹)"
              type="number"
              value={maxDiscInr}
              onChange={(e) => setMaxDiscInr(e.target.value)}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-text-primary">
                City
              </label>
              <select
                value={cityId}
                onChange={(e) => setCityId(e.target.value)}
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="">All Cities</option>
                {cities.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <Input
              label="Usage Limit"
              type="number"
              value={usageLimit}
              onChange={(e) => setUsageLimit(e.target.value)}
            />
            <Input
              label="Valid Days"
              type="number"
              value={daysValid}
              onChange={(e) => setDaysValid(e.target.value)}
            />
          </div>

          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setCreateOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createPromo.isPending}>
              Create Promo
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
