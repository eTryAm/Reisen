"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Calendar,
  Car,
  CheckCircle2,
  Info,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Badge } from "@/components/ui/Badge";
import { RentalQuoteBreakdown, RentalVehicle } from "@/types/rental";
import { useCreateRentalBooking, useQuoteRentalCar } from "@/hooks/useRentals";
import { useAuthStore } from "@/store/authStore";
import { formatINR } from "@/lib/utils";
import { formatDriverRateLabel, getDefaultRentalWindow } from "./rental-helpers";

interface RentalBookingSidebarProps {
  vehicle: RentalVehicle;
  initialStartLocal?: string;
  initialEndLocal?: string;
}

export function RentalBookingSidebar({
  vehicle,
  initialStartLocal,
  initialEndLocal,
}: RentalBookingSidebarProps) {
  const router = useRouter();
  const { user, isAuthenticated, userType } = useAuthStore();
  const [mounted, setMounted] = React.useState(false);
  React.useEffect(() => {
    setMounted(true);
  }, []);
  const defaults = React.useMemo(() => getDefaultRentalWindow(), []);

  const [startLocal, setStartLocal] = React.useState(initialStartLocal || defaults.startLocal);
  const [endLocal, setEndLocal] = React.useState(initialEndLocal || defaults.endLocal);

  const canSelfDrive = vehicle.supports_self_drive;
  const canWithDriver = vehicle.supports_with_driver && vehicle.driver_available;

  const [withDriver, setWithDriver] = React.useState<boolean>(() => {
    if (!canSelfDrive && canWithDriver) return true;
    return false;
  });

  const [pickupType, setPickupType] = React.useState<"provider_hub" | "delivery">("provider_hub");
  const [pickupAddress, setPickupAddress] = React.useState(vehicle.pickup_location_address || "");
  const [dropoffAddress, setDropoffAddress] = React.useState("");
  const [customerName, setCustomerName] = React.useState("");
  const [customerPhone, setCustomerPhone] = React.useState("");
  const [customerEmail, setCustomerEmail] = React.useState("");
  const [specialRequests, setSpecialRequests] = React.useState("");
  const [paymentMethod, setPaymentMethod] = React.useState<
    "pay_at_pickup_cash" | "provider_direct_upi"
  >("pay_at_pickup_cash");
  const [quote, setQuote] = React.useState<RentalQuoteBreakdown | null>(null);
  const [quoteError, setQuoteError] = React.useState<string | null>(null);
  const [confirmedCode, setConfirmedCode] = React.useState<string | null>(null);

  const quoteMut = useQuoteRentalCar(vehicle.id);
  const bookingMut = useCreateRentalBooking();

  // Pre-fill authenticated passenger details once
  React.useEffect(() => {
    if (user) {
      setCustomerName((prev) => prev || user.full_name || "");
      setCustomerPhone((prev) => prev || user.mobile_number || "");
      setCustomerEmail((prev) => prev || user.email || "");
    }
  }, [user]);

  React.useEffect(() => {
    if (pickupType === "provider_hub") {
      setPickupAddress(vehicle.pickup_location_address || "");
    }
  }, [pickupType, vehicle.pickup_location_address]);

  const startIso = React.useMemo(() => {
    const d = new Date(startLocal);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
  }, [startLocal]);

  const endIso = React.useMemo(() => {
    const d = new Date(endLocal);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
  }, [endLocal]);

  // Trigger server quote whenever dates or driver mode change
  React.useEffect(() => {
    if (!startIso || !endIso) {
      setQuote(null);
      setQuoteError("Please choose both pickup and return date/time.");
      return;
    }
    if (new Date(endIso) <= new Date(startIso)) {
      setQuote(null);
      setQuoteError("Return time must be after pickup time.");
      return;
    }
    if (withDriver && !canWithDriver) {
      setWithDriver(false);
      return;
    }
    if (!withDriver && !canSelfDrive && !canWithDriver) {
      setQuoteError("No rental mode is currently active for this vehicle.");
      return;
    }

    let cancelled = false;
    setQuoteError(null);
    const timer = setTimeout(async () => {
      try {
        const res = await quoteMut.mutateAsync({
          start_at: startIso,
          end_at: endIso,
          with_driver: withDriver,
        });
        if (!cancelled) setQuote(res);
      } catch (err) {
        if (!cancelled) {
          setQuote(null);
          setQuoteError(err instanceof Error ? err.message : "Could not load price quote.");
        }
      }
    }, 180);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vehicle.id, startIso, endIso, withDriver]);

  const resolvedType = user?.user_type || userType;
  const isPassenger = isAuthenticated && resolvedType === "passenger";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!startIso || !endIso || !quote || !quote.is_available) return;
    if (!isPassenger) {
      const params = new URLSearchParams();
      if (startLocal) params.set("start", startLocal);
      if (endLocal) params.set("end", endLocal);
      const nextUrl = `/cars/${vehicle.id}${params.toString() ? `?${params.toString()}` : ""}`;
      router.push(`/auth/passenger?next=${encodeURIComponent(nextUrl)}`);
      return;
    }

    const idempotencyKey =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `rental-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

    const created = await bookingMut.mutateAsync({
      vehicle_id: vehicle.id,
      start_at: startIso,
      end_at: endIso,
      with_driver: withDriver,
      pickup_type: pickupType,
      pickup_address: pickupAddress.trim() || vehicle.pickup_location_address,
      dropoff_address: dropoffAddress.trim() || undefined,
      customer_name: customerName.trim() || undefined,
      customer_phone: customerPhone.trim() || undefined,
      customer_email: customerEmail.trim() || undefined,
      special_requests: specialRequests.trim() || undefined,
      payment_method: paymentMethod,
      idempotency_key: idempotencyKey,
    });
    setConfirmedCode(created.booking_code);
  };

  if (confirmedCode) {
    return (
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-6 space-y-4">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="h-6 w-6 shrink-0 text-emerald-600 mt-0.5" />
          <div>
            <h3 className="text-lg font-bold text-emerald-950">Booking Request Submitted!</h3>
            <p className="mt-1 text-sm text-emerald-800">
              Reference <span className="font-mono font-bold">{confirmedCode}</span> has been sent to{" "}
              <strong>{vehicle.provider?.business_name || "the rental partner"}</strong>.
            </p>
          </div>
        </div>
        <div className="rounded-xl bg-white p-3.5 text-xs text-text-secondary space-y-1 border border-emerald-100">
          <p>
            <strong>Rental Mode:</strong> {withDriver ? "With Driver" : "Self-Drive"}
          </p>
          {quote && (
            <>
              <p>
                <strong>Total Rental Charges:</strong> {formatINR(quote.total_rental_paise)}
              </p>
              <p>
                <strong>Refundable Security Deposit (collected separately):</strong>{" "}
                {formatINR(quote.security_deposit_paise)}
              </p>
            </>
          )}
        </div>
        <div className="flex flex-col gap-2">
          <Link
            href="/rentals"
            className="inline-flex h-10 w-full items-center justify-center rounded-lg bg-brand-500 px-4 text-sm font-semibold text-white hover:bg-brand-600"
          >
            Track Booking in My Rentals
          </Link>
          <Button
            variant="outline"
            className="w-full"
            onClick={() => setConfirmedCode(null)}
          >
            Make Another Request
          </Button>
        </div>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-2xl border border-surface-border bg-surface-primary p-5 shadow-card space-y-5"
    >
      <div className="flex items-baseline justify-between border-b border-surface-border pb-4">
        <div>
          <span className="text-2xl font-extrabold text-text-primary">
            {formatINR(vehicle.pricing?.daily_rate_paise ?? 0)}
          </span>
          <span className="text-sm text-text-secondary"> / day</span>
          {vehicle.pricing?.hourly_rate_paise ? (
            <p className="text-xs text-text-muted">
              From {formatINR(vehicle.pricing.hourly_rate_paise)}/hr for short trips
            </p>
          ) : null}
        </div>
        {vehicle.provider?.is_verified && (
          <Badge variant="success" className="text-[11px]">
            Verified Partner
          </Badge>
        )}
      </div>

      {/* Self-Drive vs With Driver Selector */}
      <div className="space-y-2">
        <label className="block text-xs font-semibold uppercase tracking-wide text-text-secondary">
          Rental Mode
        </label>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={!canSelfDrive}
            onClick={() => setWithDriver(false)}
            className={`rounded-xl border p-3 text-left transition-all ${
              !withDriver && canSelfDrive
                ? "border-brand-500 bg-brand-50/70 ring-1 ring-brand-500"
                : "border-surface-border bg-surface-primary hover:bg-surface-secondary"
            } disabled:cursor-not-allowed disabled:opacity-50`}
          >
            <div className="flex items-center gap-1.5 text-sm font-semibold text-text-primary">
              <Car className="h-4 w-4 text-brand-500" />
              Self-Drive
            </div>
            <p className="mt-0.5 text-[11px] text-text-muted">
              {canSelfDrive ? "Drive yourself" : "Not offered"}
            </p>
          </button>

          <button
            type="button"
            disabled={!canWithDriver}
            onClick={() => setWithDriver(true)}
            className={`rounded-xl border p-3 text-left transition-all ${
              withDriver && canWithDriver
                ? "border-brand-500 bg-brand-50/70 ring-1 ring-brand-500"
                : "border-surface-border bg-surface-primary hover:bg-surface-secondary"
            } disabled:cursor-not-allowed disabled:opacity-50`}
          >
            <div className="flex items-center gap-1.5 text-sm font-semibold text-text-primary">
              <UserCheck className="h-4 w-4 text-brand-500" />
              With Driver
            </div>
            <p className="mt-0.5 text-[11px] text-text-muted">
              {canWithDriver
                ? `+${formatDriverRateLabel(
                    vehicle.driver_charge_paise,
                    vehicle.driver_charge_type
                  )}`
                : "Driver unavailable"}
            </p>
          </button>
        </div>
        {withDriver && (vehicle.driver_availability_hours || vehicle.driver_terms) && (
          <div className="rounded-lg bg-brand-50/60 p-2.5 text-xs text-brand-900 space-y-1 border border-brand-100">
            {vehicle.driver_availability_hours && (
              <p>
                <strong>Driver hours:</strong> {vehicle.driver_availability_hours}
              </p>
            )}
            {vehicle.driver_terms && <p>{vehicle.driver_terms}</p>}
          </div>
        )}
      </div>

      {/* Pickup & Return Date/Time */}
      <div className="space-y-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-text-secondary">
          <Calendar className="h-3.5 w-3.5 text-brand-500" />
          Trip Dates & Time
        </div>
        <div className="grid grid-cols-1 gap-3">
          <Input
            label="Pickup Date & Time"
            type="datetime-local"
            value={startLocal}
            onChange={(e) => setStartLocal(e.target.value)}
            required
          />
          <Input
            label="Return Date & Time"
            type="datetime-local"
            value={endLocal}
            onChange={(e) => setEndLocal(e.target.value)}
            required
          />
        </div>
      </div>

      {/* Live Quote Breakdown */}
      {quoteError && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <AlertCircle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
          <span>{quoteError}</span>
        </div>
      )}

      {quote && (
        <div className="rounded-xl border border-surface-border bg-surface-secondary/70 p-4 space-y-2.5 text-sm">
          {!quote.is_available && (
            <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-800">
              <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" />
              <span>{quote.availability_reason || "Car unavailable for these dates."}</span>
            </div>
          )}

          <div className="flex justify-between text-xs text-text-secondary">
            <span>
              Base Rental ({quote.duration_hours.toFixed(1)} hrs · {quote.pricing_unit_applied})
            </span>
            <span className="font-medium text-text-primary">
              {formatINR(quote.base_rental_paise)}
            </span>
          </div>

          {quote.weekend_peak_adjustment_paise > 0 && (
            <div className="flex justify-between text-xs text-text-secondary">
              <span>Weekend / Peak Adjustment</span>
              <span className="font-medium text-text-primary">
                +{formatINR(quote.weekend_peak_adjustment_paise)}
              </span>
            </div>
          )}

          {quote.driver_charge_paise > 0 && (
            <div className="flex justify-between text-xs text-text-secondary">
              <span>Driver Allowance</span>
              <span className="font-medium text-brand-700">
                +{formatINR(quote.driver_charge_paise)}
              </span>
            </div>
          )}

          {quote.extra_charges_items.map((item, i) => (
            <div key={i} className="flex justify-between text-xs text-text-secondary">
              <span>{item.label}</span>
              <span className="font-medium text-text-primary">+{formatINR(item.total_paise)}</span>
            </div>
          ))}

          {quote.tax_paise > 0 && (
            <div className="flex justify-between text-xs text-text-secondary">
              <span>Taxes ({vehicle.pricing?.tax_percent ?? 0}%)</span>
              <span className="font-medium text-text-primary">{formatINR(quote.tax_paise)}</span>
            </div>
          )}

          {quote.platform_fee_paise > 0 && (
            <div className="flex justify-between text-xs text-text-secondary">
              <span>Platform Convenience Fee</span>
              <span className="font-medium text-text-primary">
                {formatINR(quote.platform_fee_paise)}
              </span>
            </div>
          )}

          <div className="flex justify-between border-t border-surface-border pt-2 font-bold text-text-primary">
            <span>Total Rental Cost</span>
            <span>{formatINR(quote.total_rental_paise)}</span>
          </div>

          <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5 text-xs space-y-1">
            <div className="flex justify-between font-semibold text-emerald-950">
              <span className="flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                Refundable Security Deposit
              </span>
              <span>{formatINR(quote.security_deposit_paise)}</span>
            </div>
            <p className="text-[11px] text-emerald-800">
              Collected separately by partner at handover and refunded after vehicle inspection.
            </p>
          </div>
        </div>
      )}

      {/* Pickup & Contact Fields */}
      <div className="space-y-3 border-t border-surface-border pt-4">
        <div className="space-y-1.5">
          <label className="block text-xs font-medium text-text-primary">Handover Option</label>
          <select
            value={pickupType}
            onChange={(e) => setPickupType(e.target.value as "provider_hub" | "delivery")}
            className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm text-text-primary focus-ring"
          >
            <option value="provider_hub">Pick up at Partner Hub</option>
            <option value="delivery">Request Doorstep Delivery (if supported)</option>
          </select>
        </div>

        <Input
          label={pickupType === "delivery" ? "Delivery Pickup Address" : "Pickup Hub Address"}
          value={pickupAddress}
          onChange={(e) => setPickupAddress(e.target.value)}
          disabled={pickupType === "provider_hub"}
          placeholder="Enter full pickup address"
          required
        />

        <Input
          label="Drop-off Address (optional)"
          value={dropoffAddress}
          onChange={(e) => setDropoffAddress(e.target.value)}
          placeholder="Same as pickup hub if blank"
        />

        {isPassenger && (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Input
                label="Contact Name"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                required
              />
              <Input
                label="Mobile Number"
                value={customerPhone}
                onChange={(e) => setCustomerPhone(e.target.value)}
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-text-primary">
                Payment Preference
              </label>
              <select
                value={paymentMethod}
                onChange={(e) =>
                  setPaymentMethod(
                    e.target.value as "pay_at_pickup_cash" | "provider_direct_upi"
                  )
                }
                className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm text-text-primary focus-ring"
              >
                <option value="pay_at_pickup_cash">Pay at Pickup (Cash)</option>
                <option value="provider_direct_upi">Pay Partner Direct via UPI at Handover</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-text-primary">
                Notes for Partner (optional)
              </label>
              <textarea
                rows={2}
                value={specialRequests}
                onChange={(e) => setSpecialRequests(e.target.value)}
                placeholder="Flight arrival time, child seat query, etc."
                className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus-ring"
              />
            </div>
          </>
        )}
      </div>

      {mounted && !isPassenger && (
        <div className="flex items-start gap-2 rounded-xl border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900">
          <Info className="h-4 w-4 shrink-0 text-blue-600 mt-0.5" />
          <div>
            Sign in with your passenger account to submit this rental booking request.
            {isAuthenticated && resolvedType !== "passenger" && (
              <span className="mt-1 block font-medium text-amber-700">
                Currently signed in as {resolvedType}. Switch to a passenger account to book.
              </span>
            )}
          </div>
        </div>
      )}

      <Button
        type="submit"
        size="lg"
        className="w-full"
        isLoading={bookingMut.isPending}
        disabled={Boolean(quote && !quote.is_available) || Boolean(quoteError)}
      >
        {isPassenger
          ? quote?.is_available === false
            ? "Unavailable for Selected Dates"
            : "Request Car Booking"
          : "Sign In as Passenger to Book"}
      </Button>
    </form>
  );
}
