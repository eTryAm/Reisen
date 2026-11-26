import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { rideStatusLabel } from "@/lib/utils";

interface StatusBadgeProps {
  status: string;
  className?: string;
}

const statusVariantMap: Record<string, BadgeProps["variant"]> = {
  REQUESTED: "default",
  SEARCHING_CAPTAIN: "info",
  CAPTAIN_ASSIGNED: "purple",
  CAPTAIN_ARRIVING: "warning",
  CAPTAIN_ARRIVED: "warning",
  IN_PROGRESS: "success",
  COMPLETED: "dark",
  CANCELLED_BY_PASSENGER: "error",
  CANCELLED_BY_CAPTAIN: "error",
  CANCELLED_BY_ADMIN: "error",
  NO_CAPTAIN_AVAILABLE: "error",
  EXPIRED: "default",
};

export function StatusBadge({ status, className }: StatusBadgeProps) {
  const variant = statusVariantMap[status] ?? "default";
  return (
    <Badge variant={variant} className={className}>
      {rideStatusLabel(status)}
    </Badge>
  );
}
