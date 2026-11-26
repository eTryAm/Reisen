"use client";

import * as React from "react";
import * as Tabs from "@radix-ui/react-tabs";
import { AlertTriangle, IndianRupee, Receipt, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useCashCollections,
  useFinancialLedgerEntries,
  useFinancialSummary,
} from "@/hooks/usePlatform";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { cn, formatINR } from "@/lib/utils";

export default function AdminLedgerPage() {
  const selectedCityId = useAdminScopeStore((s) => s.selectedCityId);
  const [tab, setTab] = React.useState<"ledger" | "collections">("ledger");
  const [entityType, setEntityType] = React.useState("");
  const [txType, setTxType] = React.useState("");
  const [ledgerPage, setLedgerPage] = React.useState(1);
  const [collPage, setCollPage] = React.useState(1);

  const summaryQuery = useFinancialSummary(selectedCityId || undefined);
  const ledgerQuery = useFinancialLedgerEntries({
    page: ledgerPage,
    size: 20,
    ...(entityType ? { entity_type: entityType } : {}),
    ...(txType ? { transaction_type: txType } : {}),
  });
  const collectionsQuery = useCashCollections(collPage, 20);

  const summary = summaryQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Financial Ledger &amp; Cash Collections
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Double-entry accounting trail across captains, platform commissions,
            and ride cash collections.
          </p>
        </div>

        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            summaryQuery.refetch();
            ledgerQuery.refetch();
            collectionsQuery.refetch();
          }}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh
        </Button>
      </div>

      {/* Summary KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-text-secondary">
              Total Gross Fare
            </p>
            <p className="mt-1.5 text-2xl font-bold text-text-primary">
              {formatINR(summary?.total_gross_fare_paise ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card className="border-brand-200 bg-brand-50/40">
          <CardContent className="p-5">
            <p className="text-xs font-medium text-brand-700">
              Total Platform Commission
            </p>
            <p className="mt-1.5 text-2xl font-bold text-brand-600">
              {formatINR(summary?.total_commission_paise ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-text-secondary">
              Captain Net Payouts
            </p>
            <p className="mt-1.5 text-2xl font-bold text-status-success">
              {formatINR(summary?.total_captain_payout_paise ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-xs font-medium text-text-secondary">
              Outstanding Captain Dues
            </p>
            <p className="mt-1.5 text-2xl font-bold text-amber-600">
              {formatINR(summary?.outstanding_captain_dues_paise ?? 0)}
            </p>
          </CardContent>
        </Card>
      </div>

      <Tabs.Root
        value={tab}
        onValueChange={(v) => setTab(v as "ledger" | "collections")}
      >
        <Tabs.List className="flex gap-2 border-b border-surface-border pb-3">
          <Tabs.Trigger
            value="ledger"
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium",
              tab === "ledger"
                ? "bg-brand-500 text-white"
                : "bg-surface-primary text-text-secondary hover:bg-surface-tertiary"
            )}
          >
            <Receipt className="h-4 w-4" />
            Ledger Entries
          </Tabs.Trigger>
          <Tabs.Trigger
            value="collections"
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium",
              tab === "collections"
                ? "bg-brand-500 text-white"
                : "bg-surface-primary text-text-secondary hover:bg-surface-tertiary"
            )}
          >
            <IndianRupee className="h-4 w-4" />
            Cash Collections
          </Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="ledger" className="space-y-4 pt-5">
          <Card>
            <CardContent className="grid gap-3 p-4 sm:grid-cols-2">
              <select
                value={entityType}
                onChange={(e) => {
                  setEntityType(e.target.value);
                  setLedgerPage(1);
                }}
                aria-label="Filter by entity type"
                className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="">All Entities</option>
                <option value="captain">Captain</option>
                <option value="platform">Platform</option>
                <option value="passenger">Passenger</option>
              </select>
              <select
                value={txType}
                onChange={(e) => {
                  setTxType(e.target.value);
                  setLedgerPage(1);
                }}
                aria-label="Filter by transaction type"
                className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
              >
                <option value="">All Transaction Types</option>
                <option value="ride_earning">Ride Earning</option>
                <option value="commission">Commission</option>
                <option value="settlement">Settlement</option>
                <option value="adjustment">Adjustment</option>
              </select>
            </CardContent>
          </Card>

          {ledgerQuery.isLoading ? (
            <LoadingSpinner label="Loading ledger entries..." />
          ) : ledgerQuery.isError ? (
            <Card className="border-red-200 bg-red-50/40">
              <CardContent className="flex items-center justify-between p-5 text-sm text-red-900">
                <span className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-status-error" />
                  {extractApiErrorMessage(ledgerQuery.error)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => ledgerQuery.refetch()}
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
                        <th className="px-5 py-3 font-semibold">Entity</th>
                        <th className="px-5 py-3 font-semibold">Type</th>
                        <th className="px-5 py-3 font-semibold">Description</th>
                        <th className="px-5 py-3 text-right font-semibold">
                          Amount
                        </th>
                        <th className="px-5 py-3 text-right font-semibold">
                          Balance After
                        </th>
                        <th className="px-5 py-3 font-semibold">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {(ledgerQuery.data?.items ?? []).map((entry) => (
                        <tr key={entry.id}>
                          <td className="px-5 py-3.5">
                            <Badge variant="default" className="capitalize">
                              {entry.entity_type}
                            </Badge>
                          </td>
                          <td className="px-5 py-3.5 text-xs font-semibold capitalize">
                            {entry.transaction_type.replace("_", " ")}
                          </td>
                          <td className="px-5 py-3.5 text-text-secondary">
                            {entry.description}
                          </td>
                          <td
                            className={cn(
                              "px-5 py-3.5 text-right font-bold",
                              entry.amount_paise >= 0
                                ? "text-status-success"
                                : "text-status-error"
                            )}
                          >
                            {entry.amount_paise >= 0 ? "+" : ""}
                            {formatINR(entry.amount_paise)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-medium">
                            {formatINR(entry.balance_after_paise)}
                          </td>
                          <td className="px-5 py-3.5 text-xs text-text-muted">
                            {new Date(entry.created_at).toLocaleString("en-IN")}
                          </td>
                        </tr>
                      ))}
                      {(ledgerQuery.data?.items ?? []).length === 0 && (
                        <tr>
                          <td
                            colSpan={6}
                            className="px-5 py-10 text-center text-sm text-text-muted"
                          >
                            No ledger entries found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>

                <div className="flex items-center justify-between border-t border-surface-border px-5 py-3 text-xs text-text-secondary">
                  <span>
                    Page {ledgerPage} of {Math.max(1, ledgerQuery.data?.pages ?? 1)}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={ledgerPage <= 1}
                      onClick={() => setLedgerPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={ledgerPage >= (ledgerQuery.data?.pages ?? 1)}
                      onClick={() => setLedgerPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </Tabs.Content>

        <Tabs.Content value="collections" className="pt-5">
          {collectionsQuery.isLoading ? (
            <LoadingSpinner label="Loading cash collections..." />
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                      <tr>
                        <th className="px-5 py-3 font-semibold">Ride ID</th>
                        <th className="px-5 py-3 font-semibold">Captain</th>
                        <th className="px-5 py-3 text-right font-semibold">
                          Total Fare
                        </th>
                        <th className="px-5 py-3 text-right font-semibold">
                          Commission
                        </th>
                        <th className="px-5 py-3 text-right font-semibold">
                          Captain Earning
                        </th>
                        <th className="px-5 py-3 font-semibold">Collected</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {(collectionsQuery.data?.items ?? []).map((c) => (
                        <tr key={c.id}>
                          <td className="px-5 py-3.5 font-mono text-xs">
                            {c.ride_id.slice(0, 8)}
                          </td>
                          <td className="px-5 py-3.5 font-medium">
                            {c.captain_name || c.captain_id.slice(0, 8)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-semibold">
                            {formatINR(c.total_fare_paise)}
                          </td>
                          <td className="px-5 py-3.5 text-right text-brand-600 font-medium">
                            {formatINR(c.commission_paise)}
                          </td>
                          <td className="px-5 py-3.5 text-right text-status-success font-bold">
                            {formatINR(c.captain_earning_paise)}
                          </td>
                          <td className="px-5 py-3.5 text-xs text-text-muted">
                            {new Date(c.collected_at).toLocaleString("en-IN")}
                          </td>
                        </tr>
                      ))}
                      {(collectionsQuery.data?.items ?? []).length === 0 && (
                        <tr>
                          <td
                            colSpan={6}
                            className="px-5 py-10 text-center text-sm text-text-muted"
                          >
                            No cash collections recorded yet.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>

                <div className="flex items-center justify-between border-t border-surface-border px-5 py-3 text-xs text-text-secondary">
                  <span>
                    Page {collPage} of{" "}
                    {Math.max(1, collectionsQuery.data?.pages ?? 1)}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={collPage <= 1}
                      onClick={() => setCollPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={
                        collPage >= (collectionsQuery.data?.pages ?? 1)
                      }
                      onClick={() => setCollPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
