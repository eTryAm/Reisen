"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Phone,
  ShieldCheck,
  User,
} from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { OTPInput } from "@/components/ui/OTPInput";
import { PhoneInput } from "@/components/shared/PhoneInput";
import { GoogleSignInButton } from "@/components/auth/GoogleSignInButton";
import {
  useAuthProviders,
  useGoogleAuth,
  usePasswordLogin,
  usePasswordRegister,
  useRequestOTP,
  useVerifyOTP,
} from "@/hooks/useAuth";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { apiClient } from "@/lib/api-client";
import { CUSTOMER_ORIGIN } from "@/lib/captain-routing";
import { useAuthStore } from "@/store/authStore";
import { GoogleAuthPayload } from "@/types/auth";
import { cn } from "@/lib/utils";

interface PortalAuthCardProps {
  role: "passenger" | "captain";
}

type AuthTab = "signin" | "signup";
type AuthView = "credentials" | "otp";

export function PortalAuthCard({ role }: PortalAuthCardProps) {
  const router = useRouter();
  const isCaptain = role === "captain";
  const targetRoute = isCaptain ? "/captain" : "/ride";

  const [checkingSession, setCheckingSession] = React.useState(true);
  const [view, setView] = React.useState<AuthView>("credentials");
  const [tab, setTab] = React.useState<AuthTab>("signin");

  // Sign In fields
  const [identifier, setIdentifier] = React.useState("");
  const [loginPassword, setLoginPassword] = React.useState("");
  const [showLoginPw, setShowLoginPw] = React.useState(false);

  // Create Account fields
  const [fullName, setFullName] = React.useState("");
  const [signupMobile, setSignupMobile] = React.useState("");
  const [signupEmail, setSignupEmail] = React.useState("");
  const [signupPassword, setSignupPassword] = React.useState("");
  const [showSignupPw, setShowSignupPw] = React.useState(false);

  // Optional OTP fields
  const [otpStep, setOtpStep] = React.useState<"phone" | "code">("phone");
  const [otpMobile, setOtpMobile] = React.useState("");
  const [otpCode, setOtpCode] = React.useState("");
  const [devOtp, setDevOtp] = React.useState<string | null>(null);
  const [countdown, setCountdown] = React.useState(0);

  const [formError, setFormError] = React.useState("");

  const providersQuery = useAuthProviders();
  const passwordLogin = usePasswordLogin(role);
  const passwordRegister = usePasswordRegister(role);
  const googleAuth = useGoogleAuth(role);
  const requestOTP = useRequestOTP(role);
  const verifyOTP = useVerifyOTP(role);

  const envGoogleClientId = (process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "").trim();
  const effectiveGoogleClientId =
    envGoogleClientId || providersQuery.data?.google_client_id || null;
  const otpEnabled = Boolean(providersQuery.data?.otp_enabled);

  // Guard against firing auto-redirect after an active signup/signin mutation already chose a route
  const authFlowStartedRef = React.useRef(false);

  // Auto-resume active session on mount so returning users go straight in without logging in again
  React.useEffect(() => {
    let active = true;
    const checkExisting = async () => {
      try {
        const currentUserType = useAuthStore.getState().userType;
        if (!authFlowStartedRef.current && currentUserType === role) {
          const valid = await apiClient.ensureValidSession();
          if (active && valid && !authFlowStartedRef.current) {
            router.replace(targetRoute);
            return;
          }
        }
      } finally {
        if (active) setCheckingSession(false);
      }
    };
    void checkExisting();
    return () => {
      active = false;
    };
  }, [role, router, targetRoute]);

  React.useEffect(() => {
    if (countdown <= 0) return;
    const timer = setInterval(() => {
      setCountdown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  const handleGoogleCredential = async (payload: GoogleAuthPayload) => {
    setFormError("");
    authFlowStartedRef.current = true;
    try {
      await googleAuth.mutateAsync(payload);
    } catch (err) {
      authFlowStartedRef.current = false;
      setFormError(extractApiErrorMessage(err, "Google Sign-In failed. Please try again."));
    }
  };

  const handlePasswordSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!identifier.trim()) {
      setFormError("Enter your 10-digit mobile number or email.");
      return;
    }
    if (!loginPassword) {
      setFormError("Enter your password.");
      return;
    }
    setFormError("");
    authFlowStartedRef.current = true;
    try {
      await passwordLogin.mutateAsync({
        identifier: identifier.trim(),
        password: loginPassword,
      });
    } catch (err) {
      authFlowStartedRef.current = false;
      setFormError(extractApiErrorMessage(err, "Invalid credentials."));
    }
  };

  const handlePasswordSignUp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (fullName.trim().length < 2) {
      setFormError("Please enter your full name.");
      return;
    }
    if (!/^[6-9]\d{9}$/.test(signupMobile)) {
      setFormError("Please enter a valid 10-digit Indian mobile number.");
      return;
    }
    if (signupPassword.length < 6) {
      setFormError("Password must be at least 6 characters.");
      return;
    }
    setFormError("");
    authFlowStartedRef.current = true;
    try {
      await passwordRegister.mutateAsync({
        full_name: fullName.trim(),
        mobile_number: `+91${signupMobile}`,
        email: signupEmail.trim() || undefined,
        password: signupPassword,
      });
    } catch (err) {
      authFlowStartedRef.current = false;
      setFormError(extractApiErrorMessage(err, "Could not create account."));
    }
  };

  const handleRequestOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^[6-9]\d{9}$/.test(otpMobile)) {
      setFormError("Please enter a valid 10-digit Indian mobile number.");
      return;
    }
    setFormError("");
    setDevOtp(null);
    try {
      const res = await requestOTP.mutateAsync({ mobile_number: `+91${otpMobile}` });
      setDevOtp(res.dev_otp ?? null);
      setOtpStep("code");
      setCountdown(30);
    } catch (err) {
      setFormError(extractApiErrorMessage(err, "Failed to request OTP."));
    }
  };

  const handleVerifyOTP = async (e: React.FormEvent) => {
    e.preventDefault();
    if (otpCode.length !== 6) return;
    setFormError("");
    try {
      await verifyOTP.mutateAsync({
        mobile_number: `+91${otpMobile}`,
        otp: otpCode,
      });
    } catch (err) {
      setFormError(extractApiErrorMessage(err, "Invalid or expired OTP."));
    }
  };

  if (checkingSession) {
    return (
      <div
        className={cn(
          "flex min-h-screen items-center justify-center",
          isCaptain
            ? "bg-slate-950 text-white"
            : "bg-gradient-to-br from-brand-50 via-white to-surface-secondary"
        )}
      >
        <LoadingSpinner size="lg" label="Checking your session..." />
      </div>
    );
  }

  return (
    <div
      className={cn(
        "flex min-h-screen flex-col items-center justify-center px-4 py-10",
        isCaptain
          ? "bg-slate-950 text-white"
          : "bg-gradient-to-br from-brand-50 via-white to-surface-secondary"
      )}
    >
      <div className="mb-5 w-full max-w-md">
        {isCaptain ? (
          <a
            href={`${CUSTOMER_ORIGIN}/`}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-400 transition-colors hover:text-brand-400"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Reisen
          </a>
        ) : (
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary transition-colors hover:text-brand-600"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Reisen
          </Link>
        )}
      </div>

      <Card
        className={cn(
          "w-full max-w-md shadow-hover",
          isCaptain
            ? "border-slate-800 bg-white text-text-primary shadow-2xl"
            : "border-surface-border"
        )}
      >
        <CardHeader className="space-y-3 pb-4 text-center">
          <div className="mx-auto flex justify-center">
            <ReisenLogo
              size="lg"
              badge={isCaptain ? "Captain Partner" : undefined}
            />
          </div>

          <div>
            <CardTitle className="text-2xl font-bold">
              {view === "otp"
                ? otpStep === "phone"
                  ? "Sign in with OTP"
                  : "Enter Verification OTP"
                : isCaptain
                  ? tab === "signin"
                    ? "Captain Sign In"
                    : "Join as a Captain"
                  : tab === "signin"
                    ? "Welcome to Reisen"
                    : "Create your account"}
            </CardTitle>
            <CardDescription className="mt-1">
              {view === "otp"
                ? otpStep === "phone"
                  ? "Receive a 1-time verification code on WhatsApp or SMS"
                  : `Enter the 6-digit code sent to +91 ${otpMobile}`
                : tab === "signin"
                  ? "Sign in once and stay logged in across rides — no repeated OTPs"
                  : isCaptain
                    ? "Set up your account once to onboard your bike and start earning"
                    : "Quick 1-time signup to book bike rides in seconds"}
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {view === "otp" ? (
            <div className="space-y-4">
              {otpStep === "phone" ? (
                <form onSubmit={handleRequestOTP} className="space-y-4">
                  <PhoneInput
                    value={otpMobile}
                    onChange={(val) => {
                      setOtpMobile(val);
                      if (formError) setFormError("");
                    }}
                    error={formError}
                  />
                  <Button
                    type="submit"
                    size="lg"
                    className="w-full"
                    isLoading={requestOTP.isPending}
                    disabled={otpMobile.length !== 10}
                  >
                    Get OTP
                  </Button>
                </form>
              ) : (
                <form onSubmit={handleVerifyOTP} className="space-y-4">
                  <OTPInput
                    value={otpCode}
                    onChange={setOtpCode}
                    disabled={verifyOTP.isPending}
                  />
                  {formError && (
                    <p className="text-center text-xs font-medium text-status-error">
                      {formError}
                    </p>
                  )}
                  {devOtp && (
                    <div className="flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-800">
                      <span>
                        Dev OTP: <span className="font-mono font-bold">{devOtp}</span>
                      </span>
                      <button
                        type="button"
                        onClick={() => setOtpCode(devOtp)}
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
                    disabled={otpCode.length !== 6}
                  >
                    Verify &amp; Continue
                  </Button>
                  <div className="flex items-center justify-between text-xs text-text-secondary">
                    <button
                      type="button"
                      onClick={() => {
                        setOtpStep("phone");
                        setOtpCode("");
                        setDevOtp(null);
                      }}
                      className="font-medium hover:text-brand-600"
                    >
                      Change number
                    </button>
                    <button
                      type="button"
                      disabled={countdown > 0}
                      onClick={() =>
                        requestOTP
                          .mutateAsync({ mobile_number: `+91${otpMobile}` })
                          .then((res) => {
                            setDevOtp(res.dev_otp ?? null);
                            setCountdown(30);
                          })
                          .catch(() => {})
                      }
                      className="font-medium text-brand-600 disabled:text-text-muted"
                    >
                      {countdown > 0 ? `Resend OTP in ${countdown}s` : "Resend OTP"}
                    </button>
                  </div>
                </form>
              )}

              <button
                type="button"
                onClick={() => {
                  setView("credentials");
                  setFormError("");
                }}
                className="block w-full text-center text-xs font-medium text-text-secondary hover:text-brand-600"
              >
                &larr; Back to Password &amp; Google Sign In
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Sign In / Create Account segmented toggle */}
              <div className="grid grid-cols-2 rounded-xl bg-surface-secondary p-1">
                <button
                  type="button"
                  onClick={() => {
                    setTab("signin");
                    setFormError("");
                  }}
                  className={cn(
                    "rounded-lg py-2 text-sm font-semibold transition-all",
                    tab === "signin"
                      ? "bg-white text-text-primary shadow-sm"
                      : "text-text-secondary hover:text-text-primary"
                  )}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setTab("signup");
                    setFormError("");
                  }}
                  className={cn(
                    "rounded-lg py-2 text-sm font-semibold transition-all",
                    tab === "signup"
                      ? "bg-white text-text-primary shadow-sm"
                      : "text-text-secondary hover:text-text-primary"
                  )}
                >
                  Create Account
                </button>
              </div>

              {tab === "signin" ? (
                <form onSubmit={handlePasswordSignIn} className="space-y-3.5">
                  <Input
                    label="Mobile Number or Email"
                    placeholder="9876543210 or you@example.com"
                    value={identifier}
                    onChange={(e) => {
                      setIdentifier(e.target.value);
                      if (formError) setFormError("");
                    }}
                    leftIcon={<Phone className="h-4 w-4" />}
                    autoComplete="username"
                  />

                  <Input
                    label="Password"
                    type={showLoginPw ? "text" : "password"}
                    placeholder="Enter your password"
                    value={loginPassword}
                    onChange={(e) => {
                      setLoginPassword(e.target.value);
                      if (formError) setFormError("");
                    }}
                    leftIcon={<Lock className="h-4 w-4" />}
                    rightIcon={
                      <button
                        type="button"
                        onClick={() => setShowLoginPw((v) => !v)}
                        className="text-text-muted hover:text-text-primary"
                        aria-label={showLoginPw ? "Hide password" : "Show password"}
                      >
                        {showLoginPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    }
                    autoComplete="current-password"
                  />

                  {formError && (
                    <p className="text-xs font-medium text-status-error">{formError}</p>
                  )}

                  <Button
                    type="submit"
                    size="lg"
                    className="w-full"
                    isLoading={passwordLogin.isPending}
                  >
                    Sign In
                  </Button>
                </form>
              ) : (
                <form onSubmit={handlePasswordSignUp} className="space-y-3.5">
                  <Input
                    label="Full Name"
                    placeholder="e.g. Aarav Sharma"
                    value={fullName}
                    onChange={(e) => {
                      setFullName(e.target.value);
                      if (formError) setFormError("");
                    }}
                    leftIcon={<User className="h-4 w-4" />}
                    autoComplete="name"
                  />

                  <PhoneInput
                    label="Mobile Number"
                    value={signupMobile}
                    onChange={(val) => {
                      setSignupMobile(val);
                      if (formError) setFormError("");
                    }}
                  />

                  <Input
                    label="Email Address (optional)"
                    type="email"
                    placeholder="you@example.com"
                    value={signupEmail}
                    onChange={(e) => {
                      setSignupEmail(e.target.value);
                      if (formError) setFormError("");
                    }}
                    leftIcon={<Mail className="h-4 w-4" />}
                    autoComplete="email"
                  />

                  <Input
                    label="Create Password"
                    type={showSignupPw ? "text" : "password"}
                    placeholder="Min 6 characters"
                    value={signupPassword}
                    onChange={(e) => {
                      setSignupPassword(e.target.value);
                      if (formError) setFormError("");
                    }}
                    leftIcon={<Lock className="h-4 w-4" />}
                    rightIcon={
                      <button
                        type="button"
                        onClick={() => setShowSignupPw((v) => !v)}
                        className="text-text-muted hover:text-text-primary"
                        aria-label={showSignupPw ? "Hide password" : "Show password"}
                      >
                        {showSignupPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    }
                    autoComplete="new-password"
                  />

                  {formError && (
                    <p className="text-xs font-medium text-status-error">{formError}</p>
                  )}

                  <Button
                    type="submit"
                    size="lg"
                    className="w-full"
                    isLoading={passwordRegister.isPending}
                  >
                    Create Account &amp; Continue
                  </Button>
                </form>
              )}

              <div className="relative flex items-center py-0.5">
                <div className="flex-grow border-t border-surface-border" />
                <span className="mx-3 shrink-0 text-[11px] font-medium uppercase tracking-wider text-text-muted">
                  or
                </span>
                <div className="flex-grow border-t border-surface-border" />
              </div>

              <GoogleSignInButton
                clientId={effectiveGoogleClientId}
                providersLoading={providersQuery.isLoading}
                isSubmitting={googleAuth.isPending}
                onCredential={handleGoogleCredential}
              />

              {otpEnabled && (
                <div className="pt-0.5 text-center">
                  <button
                    type="button"
                    onClick={() => {
                      setView("otp");
                      setOtpStep("phone");
                      setFormError("");
                    }}
                    className="text-xs font-medium text-text-secondary hover:text-brand-600"
                  >
                    Prefer a 1-time code? Sign in with Mobile OTP instead
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="flex items-center justify-center gap-1.5 border-t border-surface-border pt-3.5 text-xs text-text-muted">
            <ShieldCheck className="h-3.5 w-3.5 text-status-success" />
            {isCaptain
              ? "Verified Captain Partner Network • 90-day session persistence"
              : "Protected authentication • Stay signed in across visits"}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
