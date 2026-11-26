"use client";

import * as React from "react";
import { CheckCircle2, RefreshCw, Wallet } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import {
  useCaptainDues,
  useGenerateSettlement,
  useMarkSettlementPaid,
  useSettlements,
} from "@/hooks/usePlatform";
import { CaptainDueItem, SettlementItem } from "@/types";
import { formatINR } from "@/lib/utils";

export default function AdminSettlementsPage() {
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [page, setPage] = React.useState(1);

  const duesQuery = useCaptainDues();
  const settlementsQuery = useSettlements(page, 20, statusFilter);
  const generateSettlement = useGenerateSettlement();
  const markPaid = useMarkSettlementPaid();

  // Generate Modal
  const [genTarget, setGenTarget] = React.useState<CaptainDueItem | null>(null);
  const [adjustmentsInr, setAdjustmentsInr] = React.useState("0");
  const [notes, setNotes] = React.useState("");

  // Mark Paid Modal
  const [payTarget, setPayTarget] = React.useState<SettlementItem | null>(null);
  const [payMethod, setPayMethod] = React.useState<
    "bank_transfer" | "cash" | "adjustment"
  >("bank_transfer");
  const [refNumber, setRefNumber] = React.useState("");

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!genTarget) return;
    await generateSettlement.mutateAsync({
      captain_id: genTarget.captain_id,
      adjustments_paise: Math.round(Number(adjustmentsInr || 0) * 100),
      notes: notes.trim() || undefined,
    });
    setGenTarget(null);
    setAdjustmentsInr("0");
    setNotes("");
  };

  const handleMarkPaid = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payTarget) return;
    await markPaid.mutateAsync({
      settlementId: payTarget.id,
      payment_method: payMethod,
      reference_number: refNumber.trim() || undefined,
    });
    setPayTarget(null);
    setRefNumber("");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Captain Dues &amp; Settlements
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Generate settlement statements from outstanding captain dues and
            confirm payouts.
          </p>
        </div>

        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            duesQuery.refetch();
            settlementsQuery.refetch();
          }}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh
        </Button>
      </div>

      {/* Captain Dues Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Wallet className="h-5 w-5 text-brand-500" />
            Captain Outstanding Dues
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {duesQuery.isLoading ? (
            <div className="py-8">
              <LoadingSpinner label="Loading captain dues..." />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-5 py-3 font-semibold">Captain</th>
                    <th className="px-5 py-3 font-semibold">City</th>
                    <th className="px-5 py-3 font-semibold">Rides</th>
                    <th className="px-5 py-3 text-right font-semibold">
                      Total Earnings
                    </th>
                    <th className="px-5 py-3 text-right font-semibold">
                      Outstanding Dues
                    </th>
                    <th className="px-5 py-3 text-right font-semibold">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {(duesQuery.data ?? []).map((item) => (
                    <tr key={item.captain_id}>
                      <td className="px-5 py-3.5">
                        <p className="font-semibold text-text-primary">
                          {item.full_name || "Captain"}
                        </p>
                        <p className="text-xs text-text-muted">
                          {item.mobile_number}
                        </p>
                      </td>
                      <td className="px-5 py-3.5 text-text-secondary">
                        {item.city_name || "—"}
                      </td>
                      <td className="px-5 py-3.5">{item.total_rides}</td>
                      <td className="px-5 py-3.5 text-right font-medium">
                        {formatINR(item.total_earnings_paise)}
                      </td>
                      <td className="px-5 py-3.5 text-right font-bold text-amber-600">
                        {formatINR(item.outstanding_dues_paise)}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setGenTarget(item)}
                        >
                          Generate Settlement
                        </Button>
                      </td>
                    </tr>
                  ))}
                  {(duesQuery.data ?? []).length === 0 && (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-5 py-8 text-center text-sm text-text-muted"
                      >
                        No captains with balances found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Settlements History Table */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle className="text-lg">Settlements History</CardTitle>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter settlements by status"
            className="h-9 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="all">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="paid">Paid</option>
          </select>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                <tr>
                  <th className="px-5 py-3 font-semibold">Captain</th>
                  <th className="px-5 py-3 font-semibold">Rides</th>
                  <th className="px-5 py-3 text-right font-semibold">
                    Commission
                  </th>
                  <th className="px-5 py-3 text-right font-semibold">
                    Net Payable
                  </th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {(settlementsQuery.data?.items ?? []).map((s) => (
                  <tr key={s.id}>
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-text-primary">
                        {s.captain_name || s.captain_id.slice(0, 8)}
                      </p>
                      <p className="text-xs text-text-muted">
                        {s.captain_mobile}
                      </p>
                    </td>
                    <td className="px-5 py-3.5">{s.total_rides}</td>
                    <td className="px-5 py-3.5 text-right">
                      {formatINR(s.total_commission_paise)}
                    </td>
                    <td className="px-5 py-3.5 text-right font-bold">
                      {formatINR(s.net_payable_paise)}
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge
                        variant={s.status === "paid" ? "success" : "warning"}
                      >
                        {s.status}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {s.status !== "paid" ? (
                        <Button
                          size="sm"
                          onClick={() => setPayTarget(s)}
                          leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                        >
                          Mark Paid
                        </Button>
                      ) : (
                        <span className="text-xs text-text-muted">
                          {s.settled_at
                            ? new Date(s.settled_at).toLocaleDateString("en-IN")
                            : "Settled"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
                {(settlementsQuery.data?.items ?? []).length === 0 && (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-5 py-8 text-center text-sm text-text-muted"
                    >
                      No settlements generated yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Generate Settlement Modal */}
      <Modal
        open={!!genTarget}
        onOpenChange={(open) => !open && setGenTarget(null)}
        title="Generate Settlement"
        description={
          genTarget
            ? `${genTarget.full_name} • Current Dues: ${formatINR(
                genTarget.outstanding_dues_paise
              )}`
            : undefined
        }
      >
        <form onSubmit={handleGenerate} className="space-y-4">
          <Input
            label="Adjustments (₹, optional)"
            type="number"
            step="1"
            value={adjustmentsInr}
            onChange={(e) => setAdjustmentsInr(e.target.value)}
          />
          <Input
            label="Notes (optional)"
            placeholder="Weekly settlement batch"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setGenTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={generateSettlement.isPending}>
              Create Settlement
            </Button>
          </div>
        </form>
      </Modal>

      {/* Mark Paid Modal */}
      <Modal
        open={!!payTarget}
        onOpenChange={(open) => !open && setPayTarget(null)}
        title="Confirm Settlement Payment"
        description={
          payTarget
            ? `Record payment of ${formatINR(payTarget.net_payable_paise)} for ${
                payTarget.captain_name || "Captain"
              }`
            : undefined
        }
      >
        <form onSubmit={handleMarkPaid} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Payment Method
            </label>
            <select
              value={payMethod}
              onChange={(e) => setPayMethod(e.target.value as typeof payMethod)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="bank_transfer">Bank Transfer / UPI</option>
              <option value="cash">Cash Counter</option>
              <option value="adjustment">Ledger Adjustment</option>
            </select>
          </div>
          <Input
            label="Reference / UTR Number"
            placeholder="UTR202611250091"
            value={refNumber}
            onChange={(e) => setRefNumber(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setPayTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={markPaid.isPending}>
              Confirm Paid
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
