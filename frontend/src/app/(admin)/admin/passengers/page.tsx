"use client";

import * as React from "react";
import {
  AlertTriangle,
  RefreshCw,
  Search,
  ShieldCheck,
  ShieldOff,
  Users,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useAdminPassengers,
  useBlockPassenger,
  useUnblockPassenger,
} from "@/hooks/usePlatform";
import { AdminPassengerItem } from "@/types";

export default function AdminPassengersPage() {
  const [search, setSearch] = React.useState("");
  const [blockedFilter, setBlockedFilter] = React.useState<
    "all" | "active" | "blocked"
  >("all");
  const [blockTarget, setBlockTarget] =
    React.useState<AdminPassengerItem | null>(null);
  const [blockReason, setBlockReason] = React.useState("");

  const passengersQuery = useAdminPassengers({
    ...(search.trim() ? { search: search.trim() } : {}),
    ...(blockedFilter === "blocked"
      ? { blocked: true }
      : blockedFilter === "active"
      ? { blocked: false }
      : {}),
    limit: 50,
  });

  const blockPassenger = useBlockPassenger();
  const unblockPassenger = useUnblockPassenger();

  const handleConfirmBlock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!blockTarget || !blockReason.trim()) return;
    await blockPassenger.mutateAsync({
      passengerId: blockTarget.id,
      reason: blockReason.trim(),
    });
    setBlockTarget(null);
    setBlockReason("");
  };

  const passengers = passengersQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Passengers Management
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Search riders, inspect trip counts and ratings, and manage account
            blocks.
          </p>
        </div>

        <Button
          size="sm"
          variant="outline"
          onClick={() => passengersQuery.refetch()}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh
        </Button>
      </div>

      <Card>
        <CardContent className="grid gap-3 p-4 md:grid-cols-3">
          <div className="md:col-span-2">
            <Input
              placeholder="Search by passenger name, mobile, or email..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              leftIcon={<Search className="h-4 w-4" />}
            />
          </div>
          <select
            value={blockedFilter}
            onChange={(e) =>
              setBlockedFilter(e.target.value as typeof blockedFilter)
            }
            aria-label="Filter by block status"
            className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="all">All Passengers</option>
            <option value="active">Active Only</option>
            <option value="blocked">Blocked Only</option>
          </select>
        </CardContent>
      </Card>

      {passengersQuery.isLoading ? (
        <Card>
          <CardContent className="py-12">
            <LoadingSpinner label="Loading passengers..." />
          </CardContent>
        </Card>
      ) : passengersQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
            <AlertTriangle className="h-8 w-8 text-status-error" />
            <p className="text-sm font-semibold text-text-primary">
              {extractApiErrorMessage(passengersQuery.error)}
            </p>
            <Button
              size="sm"
              variant="outline"
              onClick={() => passengersQuery.refetch()}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : passengers.length === 0 ? (
        <EmptyState
          icon={<Users className="h-6 w-6" />}
          title="No passengers found"
          description="Try adjusting your search or filter criteria."
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-5 py-3.5 font-semibold">Passenger</th>
                    <th className="px-5 py-3.5 font-semibold">Mobile</th>
                    <th className="px-5 py-3.5 font-semibold">Total Rides</th>
                    <th className="px-5 py-3.5 font-semibold">Rating</th>
                    <th className="px-5 py-3.5 font-semibold">Status</th>
                    <th className="px-5 py-3.5 text-right font-semibold">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {passengers.map((p) => (
                    <tr key={p.id} className="hover:bg-surface-secondary/60">
                      <td className="px-5 py-4">
                        <p className="font-semibold text-text-primary">
                          {p.full_name || "Reisen Rider"}
                        </p>
                        {p.email && (
                          <p className="text-xs text-text-muted">{p.email}</p>
                        )}
                      </td>
                      <td className="px-5 py-4 text-text-secondary">
                        {p.mobile_number || "—"}
                      </td>
                      <td className="px-5 py-4 font-medium">{p.total_rides}</td>
                      <td className="px-5 py-4 font-medium">
                        {p.rating_average.toFixed(1)} ★
                      </td>
                      <td className="px-5 py-4">
                        <Badge variant={p.is_blocked ? "error" : "success"}>
                          {p.is_blocked ? "Blocked" : "Active"}
                        </Badge>
                        {p.block_reason && (
                          <p className="mt-0.5 text-[11px] text-status-error">
                            {p.block_reason}
                          </p>
                        )}
                      </td>
                      <td className="px-5 py-4 text-right">
                        {p.is_blocked ? (
                          <Button
                            size="sm"
                            variant="outline"
                            isLoading={unblockPassenger.isPending}
                            onClick={() => unblockPassenger.mutate(p.id)}
                            leftIcon={<ShieldCheck className="h-3.5 w-3.5" />}
                          >
                            Unblock
                          </Button>
                        ) : (
                          <Button
                            size="sm"
                            variant="outline"
                            className="border-red-200 text-status-error hover:bg-red-50"
                            onClick={() => setBlockTarget(p)}
                            leftIcon={<ShieldOff className="h-3.5 w-3.5" />}
                          >
                            Block
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      <Modal
        open={!!blockTarget}
        onOpenChange={(open) => !open && setBlockTarget(null)}
        title="Block Passenger"
        description={`Prevent ${
          blockTarget?.full_name || blockTarget?.mobile_number
        } from requesting rides.`}
      >
        <form onSubmit={handleConfirmBlock} className="space-y-4">
          <Input
            label="Reason for blocking"
            placeholder="Repeated no-shows / safety policy violation"
            value={blockReason}
            onChange={(e) => setBlockReason(e.target.value)}
            required
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setBlockTarget(null)}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="destructive"
              isLoading={blockPassenger.isPending}
            >
              Confirm Block
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
