import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Convert paise (integer) to INR string: 1500 → "₹15" */
export function formatINR(paise: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(paise / 100);
}

/** Format distance: 0.85 km → "850 m", 1.23 km → "1.2 km" */
export function formatDistance(km: number): string {
  if (km < 1) return `${Math.round(km * 1000)} m`;
  return `${km.toFixed(1)} km`;
}

/** Format duration: 65 minutes → "1 hr 5 min" */
export function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m > 0 ? `${h} hr ${m} min` : `${h} hr`;
}

/** Ride status to human-readable label */
export function rideStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    REQUESTED: "Requested",
    SEARCHING_CAPTAIN: "Finding captain...",
    CAPTAIN_ASSIGNED: "Captain assigned",
    CAPTAIN_ARRIVING: "Captain on the way",
    CAPTAIN_ARRIVED: "Captain arrived",
    IN_PROGRESS: "On the way",
    COMPLETED: "Completed",
    CANCELLED_BY_PASSENGER: "Cancelled",
    CANCELLED_BY_CAPTAIN: "Cancelled by captain",
    CANCELLED_BY_ADMIN: "Cancelled",
    NO_CAPTAIN_AVAILABLE: "No captain available",
    EXPIRED: "Expired",
  };
  return labels[status] || status;
}

/** Format relative time */
export function timeAgo(date: string | Date): string {
  const now = new Date();
  const then = new Date(date);
  const seconds = Math.floor((now.getTime() - then.getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}
