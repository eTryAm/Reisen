"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Building2,
  CalendarCheck2,
  Car,
  Mail,
  MapPin,
  Phone,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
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
import {
  useCancelMyRentalBooking,
  useMyRentalBookings,
  useMyRentalDisputes,
  useRaiseRentalDispute,
} from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";
import { RentalBooking } from "@/types/rental";

const CANCELLABLE_STATUSES = new Set([
  "booking_requested",
  "pending_provider_confirmation",
  "confirmed",
  "payment_pending",
]);

export default function PassengerRentalsPage() {
  const { data: bookings = [], isLoading } = useMyRentalBookings(true);
  const { data: disputes = [] } = useMyRentalDisputes(true);
  const cancelMut = useCancelMyRentalBooking();
  const disputeMut = useRaiseRentalDispute();

  const [selectedCancelBooking, setSelectedCancelBooking] = React.useState<RentalBooking | null>(
    null
  );
  const [cancelReason, setCancelReason] = React.useState("");

  const [selectedDisputeBooking, setSelectedDisputeBooking] =
    React.useState<RentalBooking | null>(null);
  const [disputeCategory, setDisputeCategory] = React.useState("pricing_dispute");
  const [disputeSubject, setDisputeSubject] = React.useState("");
  const [disputeDescription, setDisputeDescription] = React.useState("");

  const handleCancelSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCancelBooking || cancelReason.trim().length < 3) return;
    await cancelMut.mutateAsync({
      bookingId: selectedCancelBooking.id,
      reason: cancelReason.trim(),
    });
    setSelectedCancelBooking(null);
    setCancelReason("");
  };

  const handleDisputeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDisputeBooking) return;
    await disputeMut.mutateAsync({
      bookingId: selectedDisputeBooking.id,
      category: disputeCategory,
      subject: disputeSubject.trim(),
      description: disputeDescription.trim(),
    });
    setSelectedDisputeBooking(null);
    setDisputeSubject("");
    setDisputeDescription("");
  };

  return (
    <div className="page-container py-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <CalendarCheck2 className="h-6 w-6 text-brand-500" />
            My Car Rentals
          </h1>
          <p className="text-sm text-text-secondary">
            Track rental requests, partner contact details, refundable deposits, and support tickets.
          </p>
        </div>
        <Link
          href="/cars"
          className="inline-flex h-10 items-center gap-2 rounded-lg bg-brand-500 px-4 text-sm font-semibold text-white hover:bg-brand-600"
        >
          <Car className="h-4 w-4" />
          Browse Rental Cars
        </Link>
      </div>

      {isLoading ? (
        <div className="flex min-h-[240px] items-center justify-center rounded-2xl border border-surface-border bg-surface-primary">
          <LoadingSpinner size="lg" />
        </div>
      ) : bookings.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center space-y-3">
            <Car className="mx-auto h-12 w-12 text-text-muted opacity-50" />
            <h2 className="text-lg font-bold text-text-primary">No car rental bookings yet</h2>
            <p className="mx-auto max-w-md text-sm text-text-secondary">
              Explore self-drive and chauffeur-driven cars from verified local rental providers on
              Reisen Rent a Car.
            </p>
            <div className="pt-2">
              <Link
                href="/cars"
                className="inline-flex h-10 items-center rounded-lg bg-brand-500 px-5 text-sm font-semibold text-white hover:bg-brand-600"
              >
                Explore Rental Cars
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {bookings.map((b) => {
            const meta = getRentalBookingStatusMeta(b.status);
            const canCancel = CANCELLABLE_STATUSES.has(b.status);
            return (
              <Card key={b.id} className="overflow-hidden">
                <CardContent className="p-5 sm:p-6 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-surface-border pb-4">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold rounded bg-surface-tertiary px-2 py-0.5 text-text-primary">
                          {b.booking_code}
                        </span>
                        <Badge variant={meta.variant}>{meta.label}</Badge>
                        <Badge variant="default">
                          {b.with_driver ? (
                            <span className="inline-flex items-center gap-1">
                              <UserCheck className="h-3 w-3" /> With Driver
                            </span>
                          ) : (
                            "Self-Drive"
                          )}
                        </Badge>
                      </div>
                      <h2 className="text-lg font-bold text-text-primary">
                        {b.vehicle_summary?.title || "Rental Vehicle"}
                      </h2>
                      <p className="text-xs text-text-secondary">
                        {b.city_name ? `${b.city_name} · ` : ""}
                        {formatDateTimeLocal(b.start_at)} → {formatDateTimeLocal(b.end_at)}
                      </p>
                    </div>

                    <div className="text-left sm:text-right">
                      <p className="text-lg font-extrabold text-text-primary">
                        {formatINR(b.total_rental_paise)}
                      </p>
                      <p className="text-xs text-emerald-700 font-medium flex items-center gap-1 sm:justify-end">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Deposit: {formatINR(b.security_deposit_paise)}
                      </p>
                    </div>
                  </div>

                  {b.provider_driver_disabled_conflict && (
                    <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
                      <div>
                        <strong>Driver Availability Notice:</strong> The partner updated driver
                        availability after this booking. Your original confirmed chauffeur price
                        snapshot remains preserved; contact the partner or raise a support dispute
                        if fulfillment cannot proceed.
                      </div>
                    </div>
                  )}

                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
                    {/* Partner Info */}
                    <div className="rounded-xl bg-surface-secondary p-3.5 space-y-1.5">
                      <p className="font-semibold text-text-primary flex items-center gap-1.5">
                        <Building2 className="h-4 w-4 text-brand-500" />
                        {b.provider_summary?.business_name || "Rental Partner"}
                      </p>
                      {b.pickup_address && (
                        <p className="text-text-secondary flex items-start gap-1.5">
                          <MapPin className="h-3.5 w-3.5 shrink-0 mt-0.5 text-text-muted" />
                          <span>Pickup: {b.pickup_address}</span>
                        </p>
                      )}
                      <div className="flex flex-wrap gap-3 pt-1">
                        {b.provider_summary?.contact_phone && (
                          <a
                            href={`tel:${b.provider_summary.contact_phone}`}
                            className="inline-flex items-center gap-1 font-medium text-brand-600 hover:underline"
                          >
                            <Phone className="h-3.5 w-3.5" />
                            {b.provider_summary.contact_phone}
                          </a>
                        )}
                        {b.provider_summary?.contact_email && (
                          <a
                            href={`mailto:${b.provider_summary.contact_email}`}
                            className="inline-flex items-center gap-1 font-medium text-brand-600 hover:underline"
                          >
                            <Mail className="h-3.5 w-3.5" />
                            {b.provider_summary.contact_email}
                          </a>
                        )}
                      </div>
                    </div>

                    {/* Snapshot Breakdown */}
                    <div className="rounded-xl bg-surface-secondary p-3.5 space-y-1">
                      <p className="font-semibold text-text-primary">Booking Price Snapshot</p>
                      <div className="flex justify-between text-text-secondary">
                        <span>Base ({b.pricing_unit_applied})</span>
                        <span>{formatINR(b.base_rental_paise)}</span>
                      </div>
                      {b.weekend_peak_adjustment_paise > 0 && (
                        <div className="flex justify-between text-text-secondary">
                          <span>Weekend / Peak</span>
                          <span>+{formatINR(b.weekend_peak_adjustment_paise)}</span>
                        </div>
                      )}
                      {b.driver_charge_paise > 0 && (
                        <div className="flex justify-between text-text-secondary">
                          <span>Driver Fee</span>
                          <span>+{formatINR(b.driver_charge_paise)}</span>
                        </div>
                      )}
                      {b.tax_paise > 0 && (
                        <div className="flex justify-between text-text-secondary">
                          <span>Tax</span>
                          <span>{formatINR(b.tax_paise)}</span>
                        </div>
                      )}
                      <div className="flex justify-between border-t border-surface-border pt-1 font-semibold text-text-primary">
                        <span>Total Rental</span>
                        <span>{formatINR(b.total_rental_paise)}</span>
                      </div>
                    </div>
                  </div>

                  {b.rejection_reason && (
                    <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-800">
                      <strong>Partner Note:</strong> {b.rejection_reason}
                    </p>
                  )}

                  {b.cancellation_reason && (
                    <p className="rounded-lg bg-surface-tertiary px-3 py-2 text-xs text-text-secondary">
                      <strong>Cancellation Reason:</strong> {b.cancellation_reason}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <div className="text-[11px] text-text-muted">
                      Payment method:{" "}
                      <span className="font-medium text-text-secondary">
                        {b.payment_method.replace(/_/g, " ")}
                      </span>{" "}
                      · Status:{" "}
                      <span className="font-medium text-text-secondary">
                        {b.payment_status.replace(/_/g, " ")}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {canCancel && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setSelectedCancelBooking(b);
                            setCancelReason("");
                          }}
                        >
                          Cancel Request
                        </Button>
                      )}
                      <Button
                        variant="ghost"
                        size="sm"
                        leftIcon={<ShieldAlert className="h-3.5 w-3.5" />}
                        onClick={() => {
                          setSelectedDisputeBooking(b);
                          setDisputeSubject("");
                          setDisputeDescription("");
                        }}
                      >
                        Report Issue / Dispute
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Disputes History */}
      {disputes.length > 0 && (
        <div className="space-y-3 pt-2">
          <h2 className="text-base font-bold text-text-primary">My Rental Support Disputes</h2>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {disputes.map((d) => (
              <Card key={d.id}>
                <CardContent className="p-4 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-text-primary">{d.dispute_code}</span>
                    <Badge variant={d.status === "resolved" ? "success" : "warning"}>
                      {d.status.replace(/_/g, " ")}
                    </Badge>
                  </div>
                  <p className="text-sm font-semibold text-text-primary">{d.subject}</p>
                  <p className="text-text-secondary">{d.description}</p>
                  {d.resolution_notes && (
                    <p className="rounded bg-emerald-50 p-2 text-emerald-900">
                      <strong>Resolution:</strong> {d.resolution_notes}
                    </p>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Cancel Modal */}
      <Modal
        open={Boolean(selectedCancelBooking)}
        onOpenChange={(o) => !o && setSelectedCancelBooking(null)}
        title="Cancel Rental Booking"
        description={
          selectedCancelBooking
            ? `Cancel reservation ${selectedCancelBooking.booking_code} for ${
                selectedCancelBooking.vehicle_summary?.title || "car"
              }?`
            : undefined
        }
      >
        <form onSubmit={handleCancelSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-text-primary">Cancellation Reason</label>
            <textarea
              required
              minLength={3}
              rows={3}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="e.g. Travel plans changed"
              className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setSelectedCancelBooking(null)}
            >
              Keep Booking
            </Button>
            <Button type="submit" variant="destructive" isLoading={cancelMut.isPending}>
              Confirm Cancellation
            </Button>
          </div>
        </form>
      </Modal>

      {/* Dispute Modal */}
      <Modal
        open={Boolean(selectedDisputeBooking)}
        onOpenChange={(o) => !o && setSelectedDisputeBooking(null)}
        title="Raise a Rental Issue / Dispute"
        description="Reisen Support & Operations will review your booking snapshot and coordinate resolution."
      >
        <form onSubmit={handleDisputeSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-text-primary">Category</label>
            <select
              value={disputeCategory}
              onChange={(e) => setDisputeCategory(e.target.value)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
            >
              <option value="pricing_dispute">Pricing / Billing Mismatch</option>
              <option value="vehicle_condition">Vehicle Condition / Readiness</option>
              <option value="driver_issue">Driver Issue</option>
              <option value="deposit_refund">Security Deposit Refund</option>
              <option value="cancellation_dispute">Cancellation Dispute</option>
              <option value="other">Other</option>
            </select>
          </div>
          <Input
            label="Subject"
            required
            minLength={4}
            value={disputeSubject}
            onChange={(e) => setDisputeSubject(e.target.value)}
            placeholder="Brief summary of the issue"
          />
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-text-primary">Details</label>
            <textarea
              required
              minLength={10}
              rows={4}
              value={disputeDescription}
              onChange={(e) => setDisputeDescription(e.target.value)}
              placeholder="Describe what happened, including dates/amounts..."
              className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setSelectedDisputeBooking(null)}
            >
              Close
            </Button>
            <Button type="submit" isLoading={disputeMut.isPending}>
              Submit Dispute
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
