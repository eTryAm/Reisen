"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeft, Bike, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { OTPInput } from "@/components/ui/OTPInput";
import { PhoneInput } from "@/components/shared/PhoneInput";
import { useRequestOTP, useVerifyOTP } from "@/hooks/useAuth";
import { extractApiErrorMessage } from "@/hooks/useGeography";

export default function CaptainAuthPage() {
  const [step, setStep] = React.useState<"phone" | "otp">("phone");
  const [mobile, setMobile] = React.useState("");
  const [otp, setOtp] = React.useState("");
  const [devOtp, setDevOtp] = React.useState<string | null>(null);
  const [countdown, setCountdown] = React.useState(0);
  const [phoneError, setPhoneError] = React.useState("");
  const [otpError, setOtpError] = React.useState("");

  const requestOTP = useRequestOTP("captain");
  const verifyOTP = useVerifyOTP("captain");

  React.useEffect(() => {
    if (countdown <= 0) return;
    const timer = setInterval(() => {
      setCountdown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  const handleRequestOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      setPhoneError("Please enter a valid 10-digit Indian mobile number.");
      return;
    }
    setPhoneError("");
    setOtpError("");
    setDevOtp(null);
    try {
      const res = await requestOTP.mutateAsync({ mobile_number: `+91${mobile}` });
      setDevOtp(res.dev_otp ?? null);
      setStep("otp");
      setCountdown(30);
    } catch (err) {
      setPhoneError(
        extractApiErrorMessage(err, "Failed to request OTP. Please try again.")
      );
    }
  };

  const handleResend = async () => {
    if (countdown > 0) return;
    setOtpError("");
    try {
      const res = await requestOTP.mutateAsync({ mobile_number: `+91${mobile}` });
      setDevOtp(res.dev_otp ?? null);
      setCountdown(30);
    } catch (err) {
      setOtpError(extractApiErrorMessage(err, "Failed to resend OTP."));
    }
  };

  const handleVerifyOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (otp.length !== 6) return;
    setOtpError("");
    try {
      await verifyOTP.mutateAsync({
        mobile_number: `+91${mobile}`,
        otp,
      });
    } catch (err) {
      setOtpError(
        extractApiErrorMessage(err, "Invalid or expired OTP. Please try again.")
      );
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950 px-4 py-12 text-white">
      <div className="mb-6 w-full max-w-md">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-brand-400"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Reisen
        </Link>
      </div>

      <Card className="w-full max-w-md border-slate-800 bg-white text-text-primary shadow-2xl">
        <CardHeader className="space-y-3 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-900 text-brand-500 shadow-sm">
            <Bike className="h-6 w-6" />
          </div>
          <div>
            <span className="inline-block rounded-full bg-brand-100 px-3 py-0.5 text-xs font-semibold text-brand-700">
              Captain Partner Portal
            </span>
            <CardTitle className="mt-2 text-2xl font-bold">
              {step === "phone" ? "Sign in as Captain" : "Enter Verification OTP"}
            </CardTitle>
            <CardDescription className="mt-1">
              {step === "phone"
                ? "Start earning on your bike with flexible hours and daily payouts"
                : `Enter the 6-digit OTP sent to +91 ${mobile}`}
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent className="space-y-5">
          {step === "phone" ? (
            <form onSubmit={handleRequestOTP} className="space-y-5">
              <PhoneInput
                value={mobile}
                onChange={(val) => {
                  setMobile(val);
                  if (phoneError) setPhoneError("");
                }}
                error={phoneError}
              />
              <Button
                type="submit"
                size="lg"
                className="w-full"
                isLoading={requestOTP.isPending}
                disabled={mobile.length !== 10}
              >
                Get OTP
              </Button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOTP} className="space-y-5">
              <OTPInput
                value={otp}
                onChange={setOtp}
                disabled={verifyOTP.isPending}
              />

              {otpError && (
                <p className="text-center text-xs font-medium text-status-error">
                  {otpError}
                </p>
              )}

              {devOtp && (
                <div className="flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-800">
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

              <Button
                type="submit"
                size="lg"
                className="w-full"
                isLoading={verifyOTP.isPending}
                disabled={otp.length !== 6}
              >
                Verify &amp; Open Dashboard
              </Button>

              <div className="flex items-center justify-between text-xs text-text-secondary">
                <button
                  type="button"
                  onClick={() => {
                    setStep("phone");
                    setOtp("");
                    setDevOtp(null);
                  }}
                  className="font-medium hover:text-brand-600"
                >
                  Change number
                </button>
                <button
                  type="button"
                  disabled={countdown > 0}
                  onClick={handleResend}
                  className="font-medium text-brand-600 disabled:text-text-muted"
                >
                  {countdown > 0 ? `Resend OTP in ${countdown}s` : "Resend OTP"}
                </button>
              </div>
            </form>
          )}

          <div className="flex items-center justify-center gap-1.5 border-t border-surface-border pt-4 text-xs text-text-muted">
            <ShieldCheck className="h-3.5 w-3.5 text-status-success" />
            Verified Captain Partner Network
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
