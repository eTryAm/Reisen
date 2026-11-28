"use client";

import * as React from "react";
import { ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { OTPInput } from "@/components/ui/OTPInput";
import { PhoneInput } from "@/components/shared/PhoneInput";
import {
  AuthenticatedMe,
  useRequestMobileOTP,
  useVerifyMobileOTP,
} from "@/hooks/useAuth";
import { extractApiErrorMessage } from "@/hooks/useGeography";

interface VerifyMobileOTPFormProps {
  submitLabel?: string;
  extraBusy?: boolean;
  onCancel?: () => void;
  onVerified?: (me: AuthenticatedMe) => void | Promise<void>;
}

export function VerifyMobileOTPForm({
  submitLabel = "Verify & Save Number",
  extraBusy = false,
  onCancel,
  onVerified,
}: VerifyMobileOTPFormProps) {
  const [step, setStep] = React.useState<"phone" | "otp">("phone");
  const [mobile, setMobile] = React.useState("");
  const [otp, setOtp] = React.useState("");
  const [devOtp, setDevOtp] = React.useState<string | null>(null);
  const [countdown, setCountdown] = React.useState(0);
  const [error, setError] = React.useState("");

  const requestMobileOTP = useRequestMobileOTP();
  const verifyMobileOTP = useVerifyMobileOTP();

  React.useEffect(() => {
    if (countdown <= 0) return;
    const timer = setInterval(() => {
      setCountdown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  const handleSendOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      setError("Please enter a valid 10-digit Indian mobile number.");
      return;
    }
    setError("");
    setDevOtp(null);
    try {
      const res = await requestMobileOTP.mutateAsync({
        mobile_number: `+91${mobile}`,
      });
      setDevOtp(res.dev_otp ?? null);
      setStep("otp");
      setCountdown(30);
    } catch (err) {
      setError(
        extractApiErrorMessage(err, "Failed to send OTP. Please try again.")
      );
    }
  };

  const handleResend = async () => {
    if (countdown > 0) return;
    setError("");
    try {
      const res = await requestMobileOTP.mutateAsync({
        mobile_number: `+91${mobile}`,
      });
      setDevOtp(res.dev_otp ?? null);
      setCountdown(30);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to resend OTP."));
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (otp.length !== 6) return;
    setError("");
    try {
      const updated = await verifyMobileOTP.mutateAsync({
        mobile_number: `+91${mobile}`,
        otp,
      });
      setOtp("");
      if (onVerified) {
        await onVerified(updated);
      }
    } catch (err) {
      setError(
        extractApiErrorMessage(err, "Invalid or expired OTP. Please try again.")
      );
    }
  };

  if (step === "phone") {
    return (
      <form onSubmit={handleSendOTP} className="space-y-4">
        <PhoneInput
          label="Mobile Number"
          value={mobile}
          onChange={(val) => {
            setMobile(val);
            if (error) setError("");
          }}
          error={error}
        />
        <div className="flex items-center justify-between gap-2 text-xs text-text-muted">
          <span className="inline-flex items-center gap-1">
            <ShieldCheck className="h-3.5 w-3.5 text-status-success" />
            Verified once via 6-digit OTP
          </span>
        </div>
        <div className="flex justify-end gap-3">
          {onCancel && (
            <Button type="button" variant="outline" onClick={onCancel}>
              Cancel
            </Button>
          )}
          <Button
            type="submit"
            isLoading={requestMobileOTP.isPending}
            disabled={mobile.length !== 10}
          >
            Send OTP
          </Button>
        </div>
      </form>
    );
  }

  return (
    <form onSubmit={handleVerify} className="space-y-4">
      <p className="text-xs text-text-secondary">
        Enter the 6-digit verification code sent to{" "}
        <span className="font-semibold text-text-primary">+91 {mobile}</span>
      </p>

      <OTPInput
        value={otp}
        onChange={setOtp}
        disabled={verifyMobileOTP.isPending || extraBusy}
      />

      {error && (
        <p className="text-center text-xs font-medium text-status-error">
          {error}
        </p>
      )}

      {devOtp && (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs font-medium text-amber-800">
          <span>
            Dev OTP: <span className="font-mono font-bold">{devOtp}</span>
          </span>
          <button
            type="button"
            onClick={() => setOtp(devOtp)}
            className="rounded-md bg-amber-200/80 px-2.5 py-1 font-semibold text-amber-950 hover:bg-amber-300"
          >
            Fill {devOtp}
          </button>
        </div>
      )}

      <div className="flex items-center justify-between text-xs text-text-secondary">
        <button
          type="button"
          onClick={() => {
            setStep("phone");
            setOtp("");
            setDevOtp(null);
            setError("");
          }}
          className="font-medium hover:text-brand-600"
        >
          Change number
        </button>
        <button
          type="button"
          disabled={countdown > 0 || requestMobileOTP.isPending}
          onClick={handleResend}
          className="font-medium text-brand-600 disabled:text-text-muted"
        >
          {countdown > 0 ? `Resend OTP in ${countdown}s` : "Resend OTP"}
        </button>
      </div>

      <div className="flex justify-end gap-3">
        {onCancel && (
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <Button
          type="submit"
          isLoading={verifyMobileOTP.isPending || extraBusy}
          disabled={otp.length !== 6}
        >
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
