import { RentalBookingStatus, RentalVehicleCategory } from "@/types/rental";
import { formatINR } from "@/lib/utils";

export const RENTAL_CATEGORY_LABELS: Record<RentalVehicleCategory, string> = {
  hatchback: "Hatchback",
  sedan: "Sedan",
  compact_suv: "Compact SUV",
  suv: "SUV",
  mpv: "MPV / MUV",
  luxury: "Luxury",
  ev: "Electric (EV)",
};

export const RENTAL_CATEGORY_OPTIONS: Array<{ value: RentalVehicleCategory; label: string }> = [
  { value: "hatchback", label: "Hatchback" },
  { value: "sedan", label: "Sedan" },
  { value: "compact_suv", label: "Compact SUV" },
  { value: "suv", label: "SUV" },
  { value: "mpv", label: "MPV / MUV" },
  { value: "luxury", label: "Luxury" },
  { value: "ev", label: "Electric (EV)" },
];

export const TRANSMISSION_LABELS: Record<string, string> = {
  manual: "Manual",
  automatic: "Automatic",
};

export const FUEL_LABELS: Record<string, string> = {
  petrol: "Petrol",
  diesel: "Diesel",
  cng: "CNG",
  electric: "Electric",
  hybrid: "Hybrid",
};

export const RENTAL_BOOKING_STATUS_META: Record<
  string,
  { label: string; variant: "default" | "brand" | "success" | "warning" | "error" | "info" | "purple" }
> = {
  booking_requested: { label: "Requested", variant: "info" },
  pending_provider_confirmation: { label: "Awaiting Provider", variant: "warning" },
  confirmed: { label: "Confirmed", variant: "success" },
  payment_pending: { label: "Payment Pending", variant: "warning" },
  payment_confirmed: { label: "Payment Verified", variant: "success" },
  ready_for_pickup: { label: "Ready for Pickup", variant: "brand" },
  rental_active: { label: "Rental Active", variant: "purple" },
  completed: { label: "Completed", variant: "success" },
  cancellation_requested: { label: "Cancellation Requested", variant: "warning" },
  cancelled: { label: "Cancelled", variant: "default" },
  rejected: { label: "Declined", variant: "error" },
  disputed: { label: "Disputed", variant: "error" },
};

export function getRentalBookingStatusMeta(status: RentalBookingStatus | string) {
  return (
    RENTAL_BOOKING_STATUS_META[status] || {
      label: status.replace(/_/g, " "),
      variant: "default" as const,
    }
  );
}

export function formatDriverRateLabel(
  driverChargePaise: number,
  driverChargeType: string
): string {
  const unit =
    driverChargeType === "per_booking"
      ? "booking"
      : driverChargeType === "per_hour"
      ? "hr"
      : "day";
  return `${formatINR(driverChargePaise)}/${unit}`;
}

export function formatDateTimeLocal(isoOrDate?: string | Date | null): string {
  if (!isoOrDate) return "—";
  const d = typeof isoOrDate === "string" ? new Date(isoOrDate) : isoOrDate;
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Convert ISO string or Date to `YYYY-MM-DDTHH:mm` for `<input type="datetime-local">` */
export function toDateTimeInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

/** Sensible default upcoming rental window (tomorrow 10:00 -> day after 10:00) */
export function getDefaultRentalWindow(): { startLocal: string; endLocal: string } {
  const start = new Date();
  start.setDate(start.getDate() + 1);
  start.setHours(10, 0, 0, 0);
  const end = new Date(start.getTime() + 24 * 60 * 60 * 1000);
  return {
    startLocal: toDateTimeInputValue(start),
    endLocal: toDateTimeInputValue(end),
  };
}
