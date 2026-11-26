"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeft, KeyRound, Lock, Mail, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useAdminLogin } from "@/hooks/useAuth";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useAuthStore } from "@/store/authStore";

export default function AdminAuthPage() {
  const [step, setStep] = React.useState<"credentials" | "totp">("credentials");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [totpCode, setTotpCode] = React.useState("");
  const [error, setError] = React.useState("");
  const [mounted, setMounted] = React.useState(false);

  const { userType, checkAuth, logout } = useAuthStore();
  const adminLogin = useAdminLogin();

  React.useEffect(() => {
    setMounted(true);
  }, []);

  const alreadyAdmin = mounted && checkAuth() && userType === "admin";

  const handleCredentialsSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password.trim()) {
      setError("Email and password are required.");
      return;
    }
    setError("");
    setStep("totp");
  };

  const handleTotpSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(totpCode)) {
      setError("Enter a valid 6-digit TOTP authenticator code.");
      return;
    }
    setError("");
    try {
      await adminLogin.mutateAsync({
        email: email.trim().toLowerCase(),
        password,
        totp_code: totpCode,
      });
    } catch (err) {
      setError(
        extractApiErrorMessage(err, "Invalid email, password, or TOTP code.")
      );
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950 px-4 py-12 text-slate-100">
      <div className="mb-6 w-full max-w-md">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-brand-400"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Reisen
        </Link>
      </div>

      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-2xl">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-500/15 text-brand-400 ring-1 ring-brand-500/30">
            <ShieldAlert className="h-6 w-6" />
          </div>
          <span className="rounded-full bg-slate-800 px-3 py-0.5 text-xs font-semibold uppercase tracking-wider text-brand-400">
            Reisen Operations
          </span>
          <h1 className="mt-2 text-2xl font-bold text-white">Admin Console</h1>
          <p className="mt-1 text-sm text-slate-400">
            {alreadyAdmin
              ? "You already have an active administrator session"
              : step === "credentials"
              ? "Sign in with your administrator credentials"
              : "Two-factor authentication required"}
          </p>
        </div>

        {alreadyAdmin ? (
          <div className="space-y-3">
            <Link href="/admin" className="block">
              <Button size="lg" className="w-full">
                Continue to Admin Dashboard
              </Button>
            </Link>
            <Button
              type="button"
              variant="outline"
              size="lg"
              className="w-full border-slate-700 text-slate-200 hover:bg-slate-800"
              onClick={() => {
                logout();
                setStep("credentials");
                setError("");
              }}
            >
              Sign in with a different admin
            </Button>
          </div>
        ) : step === "credentials" ? (
          <form onSubmit={handleCredentialsSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-300">
                Work Email
              </label>
              <Input
                type="email"
                placeholder="ops@reisen.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                leftIcon={<Mail className="h-4 w-4" />}
                className="border-slate-700 bg-slate-950 text-white placeholder:text-slate-500"
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-300">
                Password
              </label>
              <Input
                type="password"
                placeholder="••••••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                leftIcon={<Lock className="h-4 w-4" />}
                className="border-slate-700 bg-slate-950 text-white placeholder:text-slate-500"
              />
            </div>

            {error && <p className="text-xs text-red-400">{error}</p>}

            <Button type="submit" size="lg" className="mt-2 w-full">
              Continue
            </Button>
          </form>
        ) : (
          <form onSubmit={handleTotpSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-slate-300">
                6-Digit TOTP Code
              </label>
              <Input
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="123456"
                value={totpCode}
                onChange={(e) =>
                  setTotpCode(e.target.value.replace(/\D/g, "").slice(0, 6))
                }
                leftIcon={<KeyRound className="h-4 w-4" />}
                className="border-slate-700 bg-slate-950 font-mono text-lg tracking-widest text-white placeholder:text-slate-500"
              />
            </div>

            {error && <p className="text-xs text-red-400">{error}</p>}

            <Button
              type="submit"
              size="lg"
              className="w-full"
              isLoading={adminLogin.isPending}
            >
              Sign in
            </Button>

            <button
              type="button"
              onClick={() => {
                setStep("credentials");
                setTotpCode("");
                setError("");
              }}
              className="w-full text-center text-xs text-slate-400 hover:text-white"
            >
              Use a different account
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
