"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bike,
  Calendar,
  HelpCircle,
  MapPin,
  Receipt,
  RefreshCw,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { FareDisplay } from "@/components/shared/FareDisplay";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { SupportTicketsSection } from "@/components/shared/SupportTicketsSection";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useCreateSupportTicket } from "@/hooks/usePassenger";
import { useRideHistory, useRideReceipt } from "@/hooks/useRides";
import { PassengerRideItem } from "@/types";
import { cn, formatDistance, formatDuration, formatINR } from "@/lib/utils";

type HistoryTab = "all" | "active" | "completed" | "cancelled";

export default function PassengerRideHistoryPage() {
  const [statusFilter, setStatusFilter] = React.useState<HistoryTab>("all");
  const [page, setPage] = React.useState(1);
  const [receiptRideId, setReceiptRideId] = React.useState<string | null>(null);
  const [supportRide, setSupportRide] = React.useState<PassengerRideItem | null>(
    null
  );

  // Support ticket form state
  const [ticketCategory, setTicketCategory] = React.useState<
    | "payment_dispute"
    | "lost_item"
    | "safety_concern"
    | "driver_behavior"
    | "app_issue"
    | "other"
  >("payment_dispute");
  const [ticketSubject, setTicketSubject] = React.useState("");
  const [ticketMessage, setTicketMessage] = React.useState("");

  const historyQuery = useRideHistory(page, 10, statusFilter);
  const receiptQuery = useRideReceipt(receiptRideId);
  const createTicket = useCreateSupportTicket();

  const rides = historyQuery.data?.items ?? [];
  const totalPages = Math.max(1, historyQuery.data?.pages ?? 1);

  const handleOpenSupport = (ride: PassengerRideItem) => {
    const refId = ride.request_id || ride.id;
    setSupportRide(ride);
    setTicketSubject(`Issue with ride ${refId.slice(0, 8)}`);
    setTicketMessage("");
  };

  const handleSubmitTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ticketSubject.trim() || !ticketMessage.trim()) return;
    await createTicket.mutateAsync({
      category: ticketCategory,
      subject: ticketSubject.trim(),
      message: ticketMessage.trim(),
      ride_id: supportRide?.ride_id ?? null,
      priority: "medium",
    });
    setSupportRide(null);
  };

  const tabs: Array<{ id: HistoryTab; label: string }> = [
    { id: "all", label: "All" },
    { id: "active", label: "Active" },
    { id: "completed", label: "Completed" },
    { id: "cancelled", label: "Cancelled" },
  ];

  return (
    <div className="page-container py-8 space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">My Rides</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Review your past bike trips, itemized receipts, and support tickets.
          </p>
        </div>

        <Link
          href="/ride"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-500 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-brand-600"
        >
          <Bike className="h-4 w-4" />
          Book New Ride
        </Link>
      </div>

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-surface-border pb-3">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => {
              setStatusFilter(tab.id);
              setPage(1);
            }}
            className={cn(
              "rounded-lg px-4 py-2 text-sm font-medium transition-colors",
              statusFilter === tab.id
                ? "bg-brand-500 text-white"
                : "bg-surface-primary text-text-secondary hover:bg-surface-tertiary"
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {historyQuery.isLoading ? (
        <div className="py-16">
          <LoadingSpinner label="Loading ride history..." />
        </div>
      ) : historyQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
            <AlertTriangle className="h-8 w-8 text-status-error" />
            <div className="space-y-1">
              <h2 className="text-base font-semibold text-text-primary">
                Could not load your rides
              </h2>
              <p className="max-w-md text-sm text-text-secondary">
                {extractApiErrorMessage(historyQuery.error)}
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => historyQuery.refetch()}
              leftIcon={<RefreshCw className="h-4 w-4" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : rides.length === 0 ? (
        <EmptyState
          icon={<Bike className="h-6 w-6" />}
          title="No rides found"
          description={
            statusFilter === "all"
              ? "Your completed, active, and cancelled Reisen rides will appear here."
              : `You have no ${statusFilter} rides.`
          }
        />
      ) : (
        <div className="space-y-4">
          {rides.map((ride) => (
            <Card key={ride.id} className="transition-shadow hover:shadow-hover">
              <CardContent className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={ride.status} />
                    {ride.vehicle_category_name && (
                      <Badge variant="info">{ride.vehicle_category_name}</Badge>
                    )}
                    {ride.city_name && (
                      <Badge variant="brand">{ride.city_name}</Badge>
                    )}
                    {ride.pickup_zone_name && (
                      <Badge variant="default">{ride.pickup_zone_name}</Badge>
                    )}
                    <span className="inline-flex items-center gap-1 text-xs text-text-muted">
                      <Calendar className="h-3.5 w-3.5" />
                      {new Date(ride.created_at).toLocaleString("en-IN", {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 text-sm font-medium text-text-primary">
                    <span className="inline-flex items-center gap-1.5">
                      <MapPin className="h-4 w-4 text-status-success" />
                      {ride.pickup_address}
                    </span>
                    <ArrowRight className="h-4 w-4 text-text-muted" />
                    <span className="inline-flex items-center gap-1.5">
                      <MapPin className="h-4 w-4 text-brand-500" />
                      {ride.destination_address}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-surface-border pt-3 sm:flex-col sm:items-end sm:border-0 sm:pt-0">
                  <p className="text-lg font-bold text-text-primary">
                    {formatINR(ride.final_fare_paise ?? ride.estimated_fare_paise ?? 0)}
                  </p>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setReceiptRideId(ride.request_id || ride.id)}
                      leftIcon={<Receipt className="h-3.5 w-3.5" />}
                    >
                      View Receipt
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleOpenSupport(ride)}
                      leftIcon={<HelpCircle className="h-3.5 w-3.5" />}
                    >
                      Need Help
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}

          {/* Pagination Controls */}
          <div className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-primary px-4 py-3 text-xs text-text-secondary">
            <span>
              Page {page} of {totalPages} ({historyQuery.data?.total ?? 0} total)
            </span>
            <div className="flex items-center gap-2">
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

      {/* Ride Receipt Modal */}
      <Modal
        open={!!receiptRideId}
        onOpenChange={(open) => !open && setReceiptRideId(null)}
        title="Ride Receipt"
        description={
          receiptQuery.data
            ? `${receiptQuery.data.city_name || "Reisen"} • Payment: ${
                receiptQuery.data.payment_method
              }`
            : undefined
        }
      >
        {receiptQuery.isLoading ? (
          <div className="py-8">
            <LoadingSpinner label="Loading itemized receipt..." />
          </div>
        ) : receiptQuery.isError ? (
          <div className="space-y-3 text-sm text-status-error">
            <p>{extractApiErrorMessage(receiptQuery.error)}</p>
            <Button
              size="sm"
              variant="outline"
              onClick={() => receiptQuery.refetch()}
            >
              Retry
            </Button>
          </div>
        ) : receiptQuery.data ? (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <StatusBadge status={receiptQuery.data.status} />
              <span className="text-xs text-text-secondary">
                {formatDistance(receiptQuery.data.distance_km)} •{" "}
                {formatDuration(receiptQuery.data.duration_minutes)}
              </span>
            </div>

            <div className="space-y-2 rounded-xl bg-surface-secondary p-3.5 text-xs">
              <p>
                <strong className="text-status-success">Pickup:</strong>{" "}
                {receiptQuery.data.pickup_address}
              </p>
              <p>
                <strong className="text-brand-600">Drop-off:</strong>{" "}
                {receiptQuery.data.destination_address}
              </p>
              <p className="text-text-muted">
                Requested:{" "}
                {new Date(receiptQuery.data.created_at).toLocaleString("en-IN")}
              </p>
            </div>

            <FareDisplay
              baseFarePaise={receiptQuery.data.base_fare_paise}
              distanceFarePaise={receiptQuery.data.distance_fare_paise}
              timeFarePaise={receiptQuery.data.time_fare_paise ?? 0}
              bookingFeePaise={receiptQuery.data.booking_fee_paise ?? 0}
              minimumFareAdjustmentPaise={
                receiptQuery.data.minimum_fare_adjustment_paise ?? 0
              }
              waitingFarePaise={receiptQuery.data.waiting_fare_paise}
              discountPaise={receiptQuery.data.promo_discount_paise}
              totalFarePaise={receiptQuery.data.final_fare_paise}
              farePolicyName={
                receiptQuery.data.vehicle_category_name
                  ? `${receiptQuery.data.vehicle_category_name} • ${receiptQuery.data.pricing_policy_name}`
                  : receiptQuery.data.pricing_policy_name
              }
            />

            <div className="flex items-center justify-between border-t border-surface-border pt-3 text-xs text-text-muted">
              <span>Payment Method: {receiptQuery.data.payment_method}</span>
              <button
                type="button"
                onClick={() => {
                  const item = rides.find(
                    (r) =>
                      (r.request_id || r.id) === receiptQuery.data?.request_id
                  );
                  setReceiptRideId(null);
                  if (item) handleOpenSupport(item);
                }}
                className="font-semibold text-brand-600 hover:underline"
              >
                Need Help / Raise Complaint
              </button>
            </div>
          </div>
        ) : null}
      </Modal>

      {/* Need Help / Support Ticket Modal */}
      <Modal
        open={!!supportRide}
        onOpenChange={(open) => !open && setSupportRide(null)}
        title="Need Help / Raise Complaint"
        description="Submit a support ticket linked to this ride."
      >
        <form onSubmit={handleSubmitTicket} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Category
            </label>
            <select
              value={ticketCategory}
              onChange={(e) =>
                setTicketCategory(e.target.value as typeof ticketCategory)
              }
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="payment_dispute">Fare / Payment Dispute</option>
              <option value="lost_item">Lost Item</option>
              <option value="safety_concern">Safety Concern</option>
              <option value="driver_behavior">Captain Behavior</option>
              <option value="app_issue">App Issue</option>
              <option value="other">Other</option>
            </select>
          </div>

          <Input
            label="Subject"
            value={ticketSubject}
            onChange={(e) => setTicketSubject(e.target.value)}
            required
          />

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Description
            </label>
            <textarea
              rows={3}
              value={ticketMessage}
              onChange={(e) => setTicketMessage(e.target.value)}
              placeholder="Explain what happened..."
              required
              className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
            />
          </div>

          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setSupportRide(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createTicket.isPending}>
              Submit Ticket
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
