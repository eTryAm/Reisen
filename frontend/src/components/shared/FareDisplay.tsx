import { formatINR, cn } from "@/lib/utils";

interface FareDisplayProps {
  baseFarePaise: number;
  distanceFarePaise: number;
  timeFarePaise?: number;
  bookingFeePaise?: number;
  minimumFareAdjustmentPaise?: number;
  waitingFarePaise?: number;
  discountPaise?: number;
  totalFarePaise: number;
  promoCode?: string | null;
  farePolicyName?: string | null;
  pricingScope?: string | null;
  waitingChargePerMinPaise?: number;
  freeWaitingMinutes?: number;
  cancellationChargePaise?: number;
  className?: string;
}

export function FareDisplay({
  baseFarePaise,
  distanceFarePaise,
  timeFarePaise = 0,
  bookingFeePaise = 0,
  minimumFareAdjustmentPaise = 0,
  waitingFarePaise = 0,
  discountPaise = 0,
  totalFarePaise,
  promoCode,
  farePolicyName,
  pricingScope,
  waitingChargePerMinPaise,
  freeWaitingMinutes,
  cancellationChargePaise,
  className,
}: FareDisplayProps) {
  return (
    <div className={cn("space-y-2 text-sm", className)}>
      {(farePolicyName || pricingScope) && (
        <div className="flex items-center justify-between text-xs text-text-muted pb-1">
          <span>{farePolicyName || "Standard Fare Policy"}</span>
          {pricingScope && (
            <span className="rounded-full bg-surface-tertiary px-2 py-0.5 font-medium capitalize text-text-secondary">
              {pricingScope.replace("_", " ")} rate
            </span>
          )}
        </div>
      )}

      <div className="flex items-center justify-between text-text-secondary">
        <span>Base fare</span>
        <span className="font-medium text-text-primary">
          {formatINR(baseFarePaise)}
        </span>
      </div>

      <div className="flex items-center justify-between text-text-secondary">
        <span>Distance charge</span>
        <span className="font-medium text-text-primary">
          {formatINR(distanceFarePaise)}
        </span>
      </div>

      {timeFarePaise > 0 && (
        <div className="flex items-center justify-between text-text-secondary">
          <span>Ride time charge</span>
          <span className="font-medium text-text-primary">
            {formatINR(timeFarePaise)}
          </span>
        </div>
      )}

      {bookingFeePaise > 0 && (
        <div className="flex items-center justify-between text-text-secondary">
          <span>Platform convenience fee</span>
          <span className="font-medium text-text-primary">
            {formatINR(bookingFeePaise)}
          </span>
        </div>
      )}

      {minimumFareAdjustmentPaise > 0 && (
        <div className="flex items-center justify-between text-text-secondary">
          <span>Minimum fare adjustment</span>
          <span className="font-medium text-text-primary">
            {formatINR(minimumFareAdjustmentPaise)}
          </span>
        </div>
      )}

      {waitingFarePaise > 0 && (
        <div className="flex items-center justify-between text-text-secondary">
          <span>Waiting fee</span>
          <span className="font-medium text-text-primary">
            {formatINR(waitingFarePaise)}
          </span>
        </div>
      )}

      {discountPaise > 0 && (
        <div className="flex items-center justify-between text-status-success">
          <span>
            Promo discount{promoCode ? ` (${promoCode.toUpperCase()})` : ""}
          </span>
          <span className="font-medium">-{formatINR(discountPaise)}</span>
        </div>
      )}

      <div className="flex items-center justify-between border-t border-surface-border pt-2 text-base font-semibold text-text-primary">
        <span>{waitingFarePaise > 0 ? "Final total" : "Estimated total"}</span>
        <span className="text-brand-600">{formatINR(totalFarePaise)}</span>
      </div>
      {waitingFarePaise === 0 && (
        <p className="text-[11px] text-text-muted">
          Route-based estimate. Final fare is settled at ride completion.
        </p>
      )}

      {(waitingChargePerMinPaise !== undefined ||
        cancellationChargePaise !== undefined) && (
        <div className="rounded-lg bg-surface-secondary px-3 py-2 text-[11px] leading-relaxed text-text-muted">
          {waitingChargePerMinPaise !== undefined && (
            <span>
              Waiting: {formatINR(waitingChargePerMinPaise)}/min after{" "}
              {freeWaitingMinutes ?? 3} free min.{" "}
            </span>
          )}
          {cancellationChargePaise !== undefined && (
            <span>
              Cancellation fee after captain dispatch:{" "}
              {formatINR(cancellationChargePaise)}.
            </span>
          )}
        </div>
      )}
    </div>
  );
}
