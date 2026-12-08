"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, KeyRound, ShieldCheck } from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useCompleteProviderActivation,
  useVerifyActivationToken,
} from "@/hooks/useRentals";
import { useAuthStore } from "@/store/authStore";
import { toast } from "@/components/ui/Toast";

function ProviderActivateContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const setTokens = useAuthStore((s) => s.setTokens);

  const verifyQuery = useVerifyActivationToken(token);
  const activateMut = useCompleteProviderActivation();

  const [confirmEmail, setConfirmEmail] = React.useState("");
  const [confirmMobile, setConfirmMobile] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [acceptTerms, setAcceptTerms] = React.useState(true);

  const handleActivate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 8) {
      toast.error("Password must be at least 8 characters");
      return;
    }
    if (password !== confirmPassword) {
      toast.error("Passwords do not match");
      return;
    }
    if (!acceptTerms) {
      toast.error("Please accept the Reisen Partner Terms");
      return;
    }

    const tokens = await activateMut.mutateAsync({
      token,
      password,
      confirm_email: confirmEmail.trim(),
      confirm_mobile: confirmMobile.trim(),
      accept_terms: acceptTerms,
    });
    setTokens(tokens);
    toast.success("Partner Account Activated!", "Welcome to the Reisen Car Rental Provider Portal.");
    router.replace("/provider");
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-surface-secondary p-4">
      <div className="mb-6">
        <Link href="/">
          <ReisenLogo size="md" badge="Partner Activation" />
        </Link>
      </div>

      <Card className="w-full max-w-lg">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-brand-500" />
            Activate Your Car Rental Partner Portal
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!token ? (
            <div className="space-y-4 text-sm text-text-secondary">
              <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-red-800">
                <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
                <p>Missing activation token in URL. Open the full invite link provided by Reisen Admin.</p>
              </div>
              <Link href="/provider/apply" className="inline-block font-semibold text-brand-600 hover:underline">
                Check application status →
              </Link>
            </div>
          ) : verifyQuery.isLoading ? (
            <div className="flex flex-col items-center py-8 gap-3">
              <LoadingSpinner size="lg" />
              <p className="text-sm text-text-secondary">Validating your single-use invite link...</p>
            </div>
          ) : verifyQuery.isError || !verifyQuery.data?.valid ? (
            <div className="space-y-4 text-sm">
              <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-red-800">
                <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold">Activation link invalid, used, or expired</p>
                  <p className="mt-1 text-xs">
                    {extractApiErrorMessage(
                      verifyQuery.error,
                      "Ask Reisen Admin to reissue a fresh activation invite link."
                    )}
                  </p>
                </div>
              </div>
              <Link href="/auth/provider" className="inline-block font-semibold text-brand-600 hover:underline">
                Already activated? Sign in to Partner Portal →
              </Link>
            </div>
          ) : (
            <form onSubmit={handleActivate} className="space-y-4">
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-950 space-y-1">
                <p className="font-bold flex items-center gap-1.5 text-sm">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Approved Partner: {verifyQuery.data.business_name}
                </p>
                <p>
                  Owner: <strong>{verifyQuery.data.owner_name}</strong>
                </p>
                <p>
                  Confirm your registered email ({verifyQuery.data.masked_email}) and mobile (
                  {verifyQuery.data.masked_mobile}) below to create your password.
                </p>
              </div>

              <Input
                label="Confirm Registered Email"
                type="email"
                required
                value={confirmEmail}
                onChange={(e) => setConfirmEmail(e.target.value)}
                placeholder="Enter full registered business email"
              />
              <Input
                label="Confirm Registered 10-Digit Mobile"
                required
                value={confirmMobile}
                onChange={(e) => setConfirmMobile(e.target.value)}
                placeholder="9876543210"
              />
              <Input
                label="Create Strong Password (min 8 chars)"
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <Input
                label="Confirm Password"
                type="password"
                required
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />

              <label className="flex items-start gap-2.5 text-xs text-text-secondary cursor-pointer">
                <input
                  type="checkbox"
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-surface-border text-brand-500"
                />
                <span>
                  I accept the Reisen Rent a Car Partner Terms, transparent pricing commitments, and
                  KYC compliance guidelines.
                </span>
              </label>

              <Button type="submit" size="lg" className="w-full" isLoading={activateMut.isPending}>
                <ShieldCheck className="mr-1.5 h-4 w-4" />
                Activate Account & Open Provider Portal
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function ProviderActivatePage() {
  return (
    <React.Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-surface-secondary">
          <LoadingSpinner size="lg" />
        </div>
      }
    >
      <ProviderActivateContent />
    </React.Suspense>
  );
}
