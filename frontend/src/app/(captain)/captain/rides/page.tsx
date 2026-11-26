"use client";

import * as React from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bike,
  Calendar,
  MapPin,
  RefreshCw,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { SupportTicketsSection } from "@/components/shared/SupportTicketsSection";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useCaptainRides } from "@/hooks/useCaptain";
import { formatINR } from "@/lib/utils";

export default function CaptainRidesPage() {
  const [page, setPage] = React.useState(1);
  const ridesQuery = useCaptainRides(page, 10);

  const rides = ridesQuery.data?.items ?? [];
  const totalPages = Math.max(1, ridesQuery.data?.pages ?? 1);

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-text-primary">Ride History</h1>
        <p className="mt-1 text-sm text-text-secondary">
          Completed and cancelled bike rides assigned to you.
        </p>
      </div>

      {ridesQuery.isLoading ? (
        <div className="py-16">
          <LoadingSpinner label="Loading ride history..." />
        </div>
      ) : ridesQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
            <AlertTriangle className="h-8 w-8 text-status-error" />
            <p className="text-sm font-semibold text-text-primary">
              {extractApiErrorMessage(ridesQuery.error)}
            </p>
            <Button
              size="sm"
              variant="outline"
              onClick={() => ridesQuery.refetch()}
              leftIcon={<RefreshCw className="h-4 w-4" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : rides.length === 0 ? (
        <EmptyState
          icon={<Bike className="h-6 w-6" />}
          title="No rides completed yet"
          description="Your accepted, completed, and cancelled rides will appear here."
        />
      ) : (
        <div className="space-y-4">
          {rides.map((ride) => (
            <Card key={ride.id}>
              <CardContent className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-mono text-xs font-semibold text-text-secondary">
                      {ride.request_id.slice(0, 8)}
                    </span>
                    <StatusBadge status={ride.status} />
                    <span className="inline-flex items-center gap-1 text-xs text-text-muted">
                      <Calendar className="h-3.5 w-3.5" />
                      {new Date(ride.created_at).toLocaleString("en-IN", {
                        day: "numeric",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-sm font-medium text-text-primary">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-4 w-4 text-status-success" />
                      {ride.pickup_address}
                    </span>
                    <ArrowRight className="h-4 w-4 text-text-muted" />
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-4 w-4 text-brand-500" />
                      {ride.destination_address}
                    </span>
                  </div>
                </div>

                <div className="text-right">
                  <p className="text-xs text-text-muted">Net Earning</p>
                  <p className="text-lg font-bold text-status-success">
                    {formatINR(
                      ride.captain_earning_paise ??
                        ride.final_fare_paise ??
                        ride.estimated_fare_paise
                    )}
                  </p>
                  {ride.commission_paise != null && (
                    <p className="text-[11px] text-text-muted">
                      Fare {formatINR(ride.final_fare_paise)} • Fee{" "}
                      {formatINR(ride.commission_paise)}
                    </p>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}

          <div className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-primary px-4 py-3 text-xs text-text-secondary">
            <span>
              Page {page} of {totalPages} ({ridesQuery.data?.total ?? 0} total)
            </span>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </div>
      )}

      <SupportTicketsSection />
    </div>
  );
}
