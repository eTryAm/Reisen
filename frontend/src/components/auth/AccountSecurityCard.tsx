"use client";

import * as React from "react";
import { CheckCircle2, Lock, Phone } from "lucide-react";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { PhoneInput } from "@/components/shared/PhoneInput";
import {
  useCompleteOnboarding,
  useCurrentUser,
  useSetPassword,
} from "@/hooks/useAuth";

interface AccountSecurityCardProps {
  mobileNumber?: string | null;
  roleLabel?: string;
}

export function AccountSecurityCard({
  mobileNumber,
  roleLabel = "rides",
}: AccountSecurityCardProps) {
  const meQuery = useCurrentUser();
  const completeOnboarding = useCompleteOnboarding();
  const setPassword = useSetPassword();

  const [mobileInput, setMobileInput] = React.useState("");
  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [passwordError, setPasswordError] = React.useState("");

  const hasPassword = Boolean(meQuery.data?.has_password);

  const handleSaveMobile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^[6-9]\d{9}$/.test(mobileInput)) return;
    await completeOnboarding.mutateAsync({
      mobile_number: `+91${mobileInput}`,
    });
    setMobileInput("");
  };

  const handleSavePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (hasPassword && !currentPassword) {
      setPasswordError("Enter your current password.");
      return;
    }
    if (newPassword.length < 6) {
      setPasswordError("New password must be at least 6 characters.");
      return;
    }
    setPasswordError("");
    try {
      await setPassword.mutateAsync({
        current_password: hasPassword ? currentPassword : undefined,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
    } catch {
      // Handled via mutation toast
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Lock className="h-4 w-4 text-brand-500" />
          Mobile Number &amp; Quick Sign-In
        </CardTitle>
        <CardDescription>
          Manage your contact mobile number and password so you never need repeated OTPs.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {!mobileNumber ? (
          <form
            onSubmit={handleSaveMobile}
            className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/70 p-4"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-amber-950">
              <Phone className="h-4 w-4 text-amber-700" />
              Add your 10-digit mobile number for {roleLabel}
            </div>
            <PhoneInput value={mobileInput} onChange={setMobileInput} />
            <div className="flex justify-end">
              <Button
                type="submit"
                size="sm"
                isLoading={completeOnboarding.isPending}
                disabled={mobileInput.length !== 10}
              >
                Save Mobile Number
              </Button>
            </div>
          </form>
        ) : (
          <div className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-secondary/50 px-4 py-3 text-sm">
            <span className="text-text-secondary">Linked Mobile Number</span>
            <span className="inline-flex items-center gap-1.5 font-semibold text-text-primary">
              <CheckCircle2 className="h-4 w-4 text-status-success" />
              {mobileNumber}
            </span>
          </div>
        )}

        <form onSubmit={handleSavePassword} className="space-y-3">
          <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
            {hasPassword ? "Change Password" : "Set a Password (Skip OTP on Future Logins)"}
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            {hasPassword && (
              <Input
                label="Current Password"
                type="password"
                placeholder="••••••••"
                value={currentPassword}
                onChange={(e) => {
                  setCurrentPassword(e.target.value);
                  if (passwordError) setPasswordError("");
                }}
              />
            )}
            <Input
              label={hasPassword ? "New Password" : "Create Password"}
              type="password"
              placeholder="Min 6 characters"
              value={newPassword}
              onChange={(e) => {
                setNewPassword(e.target.value);
                if (passwordError) setPasswordError("");
              }}
            />
          </div>
          {passwordError && (
            <p className="text-xs text-status-error">{passwordError}</p>
          )}
          <div className="flex justify-end">
            <Button
              type="submit"
              size="sm"
              variant="secondary"
              isLoading={setPassword.isPending}
              disabled={!newPassword}
            >
              {hasPassword ? "Update Password" : "Save Password"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
