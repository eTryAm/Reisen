"use client";

import * as React from "react";
import {
  AlertTriangle,
  CalendarCheck2,
  CheckCircle2,
  IndianRupee,
  Mail,
  MapPin,
  Phone,
  ShieldCheck,
  UserCheck,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import {
  formatDateTimeLocal,
  getRentalBookingStatusMeta,
} from "@/components/rental/rental-helpers";
import { useProviderBookingActions, useProviderBookings } from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";
import { RentalBooking } from "@/types/rental";

const FILTER_OPTIONS = [
  { value: "", label: "All Bookings" },
  { value: "booking_requested", label: "Pending Requests" },
  { value: "confirmed", label: "Confirmed" },
  { value: "ready_for_pickup", label: "Ready for Pickup" },
  { value: "rental_active", label: "Rental Active" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
  { value: "rejected", label: "Declined" },
];

export default function ProviderBookingsPage() {
  const [statusFilter, setStatusFilter] = React.useState("");
  const { data: bookings = [], isLoading } = useProviderBookings(statusFilter || undefined);
  const actions = useProviderBookingActions();

  const [rejectTarget, setRejectTarget] = React.useState<RentalBooking | null>(null);
  const [rejectReason, setRejectReason] = React.useState("");

  const [paymentTarget, setPaymentTarget] = React.useState<RentalBooking | null>(null);
  const [recordType, setRecordType] = React.useState<
    "rental_charge" | "security_deposit" | "deposit_refund" | "rental_refund"
  >("rental_charge");
  const [paymentMethod, setPaymentMethod] = React.useState<
    "cash" | "provider_direct_upi" | "bank_transfer"
  >("cash");
  const [amountRs, setAmountRs] = React.useState("");
  const [payStatus, setPayStatus] = React.useState<
    "pending" | "verified_paid" | "refunded" | "failed"
  >("verified_paid");
  const [extRef, setExtRef] = React.useState("");
  const [payNotes, setPayNotes] = React.useState("");

  const openPaymentModal = (b: RentalBooking) => {
    setPaymentTarget(b);
    setRecordType("rental_charge");
    setPaymentMethod("cash");
    setAmountRs(String(Math.round(b.total_rental_paise / 100)));
    setPayStatus("verified_paid");
    setExtRef("");
    setPayNotes("");
  };

  const handleRejectSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectTarget) return;
    await actions.reject.mutateAsync({
      bookingId: rejectTarget.id,
      reason: rejectReason.trim(),
    });
    setRejectTarget(null);
    setRejectReason("");
  };

  const handlePaymentSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!paymentTarget) return;
    const paise = Math.max(0, Math.round(Number(amountRs) * 100));
    await actions.recordPayment.mutateAsync({
      bookingId: paymentTarget.id,
      record_type: recordType,
      payment_method: paymentMethod,
      amount_paise: paise,
      status: payStatus,
      external_reference: extRef.trim() || undefined,
      notes: payNotes.trim() || undefined,
    });
    setPaymentTarget(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <CalendarCheck2 className="h-6 w-6 text-brand-500" />
            Rental Bookings & Payments
          </h1>
          <p className="text-sm text-text-secondary">
            Review booking requests, coordinate pickup & return, and record rental vs deposit
            settlements.
          </p>
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          {FILTER_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>

      {isLoading ? (
        <div className="flex min-h-[240px] items-center justify-center rounded-2xl border border-surface-border bg-surface-primary">
          <LoadingSpinner size="lg" />
        </div>
      ) : bookings.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-sm text-text-muted">
            No bookings found matching this filter.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {bookings.map((b) => {
            const meta = getRentalBookingStatusMeta(b.status);
            const isPendingRequest =
              b.status === "booking_requested" || b.status === "pending_provider_confirmation";
            return (
              <Card key={b.id}>
                <CardContent className="p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-surface-border pb-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold rounded bg-surface-tertiary px-2 py-0.5">
                          {b.booking_code}
                        </span>
                        <Badge variant={meta.variant}>{meta.label}</Badge>
                        {b.with_driver ? (
                          <Badge variant="brand">
                            <UserCheck className="h-3 w-3" /> With Driver
                          </Badge>
                        ) : (
                          <Badge variant="default">Self-Drive</Badge>
                        )}
                      </div>
                      <h2 className="text-base font-bold text-text-primary">
                        {b.vehicle_summary?.title || "Vehicle"}
                      </h2>
                      <p className="text-xs text-text-secondary">
                        {formatDateTimeLocal(b.start_at)} → {formatDateTimeLocal(b.end_at)}
                      </p>
                    </div>

                    <div className="text-left sm:text-right text-sm">
                      <p className="text-lg font-extrabold text-text-primary">
                        Rental: {formatINR(b.total_rental_paise)}
                      </p>
                      <p className="text-xs font-medium text-emerald-700 flex items-center gap-1 sm:justify-end">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Security Deposit: {formatINR(b.security_deposit_paise)}
                      </p>
                      <p className="text-[11px] text-text-muted">
                        Partner Net (after commission): {formatINR(b.provider_net_paise)}
                      </p>
                    </div>
                  </div>

                  {b.provider_driver_disabled_conflict && (
                    <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
                      <span>
                        <strong>Driver Availability Conflict:</strong> Driver was later disabled on
                        this vehicle. Fulfill chauffeur service per original snapshot or contact the
                        customer promptly.
                      </span>
                    </div>
                  )}

                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
                    <div className="rounded-xl bg-surface-secondary p-3 space-y-1">
                      <p className="font-semibold text-text-primary">
                        Customer: {b.customer_name || "Customer"}
                      </p>
                      <div className="flex flex-wrap gap-3">
                        {b.customer_phone && (
                          <a
                            href={`tel:${b.customer_phone}`}
                            className="inline-flex items-center gap-1 font-medium text-brand-600 hover:underline"
                          >
                            <Phone className="h-3.5 w-3.5" />
                            {b.customer_phone}
                          </a>
                        )}
                        {b.customer_email && (
                          <a
                            href={`mailto:${b.customer_email}`}
                            className="inline-flex items-center gap-1 font-medium text-brand-600 hover:underline"
                          >
                            <Mail className="h-3.5 w-3.5" />
                            {b.customer_email}
                          </a>
                        )}
                      </div>
                      {b.pickup_address && (
                        <p className="text-text-secondary flex items-start gap-1 pt-1">
                          <MapPin className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                          <span>
                            {b.pickup_type === "delivery" ? "Delivery: " : "Hub Pickup: "}
                            {b.pickup_address}
                          </span>
                        </p>
                      )}
                      {b.special_requests && (
                        <p className="text-text-secondary pt-1">
                          <strong>Customer Note:</strong> {b.special_requests}
                        </p>
                      )}
                    </div>

                    <div className="rounded-xl bg-surface-secondary p-3 space-y-1">
                      <p className="font-semibold text-text-primary">Payment Ledger</p>
                      <p className="text-text-secondary">
                        Method: {b.payment_method.replace(/_/g, " ")} · Current Status:{" "}
                        <strong>{b.payment_status.replace(/_/g, " ")}</strong>
                      </p>
                      {b.payment_records.length > 0 && (
                        <ul className="mt-1 space-y-1 border-t border-surface-border pt-1">
                          {b.payment_records.map((pr) => (
                            <li key={pr.id} className="flex justify-between">
                              <span className="capitalize">
                                {pr.record_type.replace(/_/g, " ")} ({pr.status})
                              </span>
                              <span className="font-semibold">{formatINR(pr.amount_paise)}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>

                  {/* Lifecycle Action Buttons */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <Button
                      variant="outline"
                      size="sm"
                      leftIcon={<IndianRupee className="h-3.5 w-3.5" />}
                      onClick={() => openPaymentModal(b)}
                    >
                      Record Rental / Deposit Payment
                    </Button>

                    <div className="flex flex-wrap gap-2">
                      {isPendingRequest && (
                        <>
                          <Button
                            size="sm"
                            leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                            isLoading={actions.confirm.isPending}
                            onClick={() => actions.confirm.mutate({ bookingId: b.id })}
                          >
                            Confirm Booking
                          </Button>
                          <Button
                            variant="destructive"
                            size="sm"
                            leftIcon={<XCircle className="h-3.5 w-3.5" />}
                            onClick={() => {
                              setRejectTarget(b);
                              setRejectReason("");
                            }}
                          >
                            Decline
                          </Button>
                        </>
                      )}

                      {(b.status === "confirmed" || b.status === "payment_confirmed") && (
                        <Button
                          variant="outline"
                          size="sm"
                          isLoading={actions.transition.isPending}
                          onClick={() =>
                            actions.transition.mutate({
                              bookingId: b.id,
                              targetStatus: "ready_for_pickup",
                            })
                          }
                        >
                          Mark Ready for Pickup
                        </Button>
                      )}

                      {(b.status === "confirmed" ||
                        b.status === "payment_confirmed" ||
                        b.status === "ready_for_pickup") && (
                        <Button
                          size="sm"
                          isLoading={actions.transition.isPending}
                          onClick={() =>
                            actions.transition.mutate({
                              bookingId: b.id,
                              targetStatus: "rental_active",
                            })
                          }
                        >
                          Start Rental Handover
                        </Button>
                      )}

                      {b.status === "rental_active" && (
                        <Button
                          size="sm"
                          isLoading={actions.transition.isPending}
                          onClick={() =>
                            actions.transition.mutate({
                              bookingId: b.id,
                              targetStatus: "completed",
                            })
                          }
                        >
                          Complete Rental
                        </Button>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Reject Booking Modal */}
      <Modal
        open={Boolean(rejectTarget)}
        onOpenChange={(o) => !o && setRejectTarget(null)}
        title="Decline Booking Request"
      >
        <form onSubmit={handleRejectSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-text-primary">Reason for customer</label>
            <textarea
              required
              minLength={3}
              rows={3}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="e.g. Vehicle scheduled for urgent maintenance"
              className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setRejectTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" variant="destructive" isLoading={actions.reject.isPending}>
              Decline Request
            </Button>
          </div>
        </form>
      </Modal>

      {/* Record Payment / Deposit Modal */}
      <Modal
        open={Boolean(paymentTarget)}
        onOpenChange={(o) => !o && setPaymentTarget(null)}
        title="Record Payment / Security Deposit"
        description={
          paymentTarget
            ? `Log separate rental charges or refundable deposit entries for ${paymentTarget.booking_code}.`
            : undefined
        }
      >
        <form onSubmit={handlePaymentSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-text-secondary">Entry Type</label>
              <select
                value={recordType}
                onChange={(e) => {
                  const val = e.target.value as typeof recordType;
                  setRecordType(val);
                  if (paymentTarget) {
                    if (val === "security_deposit" || val === "deposit_refund") {
                      setAmountRs(String(Math.round(paymentTarget.security_deposit_paise / 100)));
                    } else {
                      setAmountRs(String(Math.round(paymentTarget.total_rental_paise / 100)));
                    }
                  }
                }}
                className="h-10 w-full rounded-lg border border-surface-border px-3 text-sm"
              >
                <option value="rental_charge">Rental Charge Payment</option>
                <option value="security_deposit">Security Deposit Collected</option>
                <option value="deposit_refund">Security Deposit Refunded</option>
                <option value="rental_refund">Rental Charge Refunded</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-text-secondary">Method</label>
              <select
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value as typeof paymentMethod)}
                className="h-10 w-full rounded-lg border border-surface-border px-3 text-sm"
              >
                <option value="cash">Cash</option>
                <option value="provider_direct_upi">Provider Direct UPI</option>
                <option value="bank_transfer">Bank Transfer</option>
              </select>
            </div>

            <Input
              label="Amount (₹)"
              type="number"
              min={0}
              required
              value={amountRs}
              onChange={(e) => setAmountRs(e.target.value)}
            />

            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-text-secondary">Entry Status</label>
              <select
                value={payStatus}
                onChange={(e) => setPayStatus(e.target.value as typeof payStatus)}
                className="h-10 w-full rounded-lg border border-surface-border px-3 text-sm"
              >
                <option value="verified_paid">Verified / Paid</option>
                <option value="refunded">Refunded</option>
                <option value="pending">Pending</option>
                <option value="failed">Failed</option>
              </select>
            </div>
          </div>

          <Input
            label="UPI / Transaction Reference (optional)"
            value={extRef}
            onChange={(e) => setExtRef(e.target.value)}
          />
          <Input
            label="Notes (optional)"
            value={payNotes}
            onChange={(e) => setPayNotes(e.target.value)}
          />

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setPaymentTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={actions.recordPayment.isPending}>
              Save Entry
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
