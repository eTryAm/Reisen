import { cn } from "@/lib/utils";

interface CaptainStatusIndicatorProps {
  status: "online" | "offline" | "busy";
  showLabel?: boolean;
  className?: string;
}

const config = {
  online: {
    dot: "bg-captain-online",
    ring: "ring-green-200",
    label: "Online",
    text: "text-green-700",
  },
  offline: {
    dot: "bg-captain-offline",
    ring: "ring-slate-200",
    label: "Offline",
    text: "text-slate-600",
  },
  busy: {
    dot: "bg-captain-busy",
    ring: "ring-amber-200",
    label: "On a ride",
    text: "text-amber-700",
  },
};

export function CaptainStatusIndicator({
  status,
  showLabel = true,
  className,
}: CaptainStatusIndicatorProps) {
  const item = config[status];
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <span className="relative flex h-2.5 w-2.5">
        {status === "online" && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-captain-online opacity-75" />
        )}
        <span
          className={cn(
            "relative inline-flex h-2.5 w-2.5 rounded-full ring-2",
            item.dot,
            item.ring
          )}
        />
      </span>
      {showLabel && (
        <span className={cn("text-xs font-medium", item.text)}>
          {item.label}
        </span>
      )}
    </span>
  );
}
