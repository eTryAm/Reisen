"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { apiClient } from "@/lib/api-client";
import { isCaptainHostname } from "@/lib/captain-routing";
import {
  getCurrentPushEndpoint,
  syncExistingPushSubscription,
  unsubscribeLocalPushSubscription,
} from "@/lib/web-push";
import { useAuthStore } from "@/store/authStore";
import {
  AdminLoginPayload,
  AuthProvidersResponse,
  AuthTokens,
  CompleteOnboardingPayload,
  GoogleAuthPayload,
  OTPRequestPayload,
  OTPVerifyPayload,
  PasswordLoginPayload,
  PasswordRegisterPayload,
  SetPasswordPayload,
} from "@/types/auth";
import { toast } from "@/components/ui/Toast";
import { extractApiErrorMessage } from "./useGeography";

export interface AuthenticatedMe {
  id: string;
  mobile_number?: string | null;
  email?: string | null;
  full_name?: string | null;
  profile_photo_url?: string | null;
  auth_provider?: string;
  has_password?: boolean;
  has_google?: boolean;
  needs_mobile_number?: boolean;
  user_type: "passenger" | "captain" | "car_provider" | "admin";
  is_active: boolean;
  is_verified: boolean;
  roles: Array<{ name: string; city_id?: string | null }>;
  permissions: string[];
  accessible_city_ids: string[] | null;
}

export function useCurrentUser(enabled = true) {
  return useQuery({
    queryKey: ["auth", "me"],
    queryFn: () => apiClient.get<AuthenticatedMe>("/auth/me"),
    enabled: enabled && Boolean(apiClient.getAccessToken() || apiClient.getRefreshToken()),
    retry: false,
    staleTime: 60 * 1000,
  });
}

export function useAuthProviders() {
  return useQuery({
    queryKey: ["auth", "providers"],
    queryFn: () => apiClient.get<AuthProvidersResponse>("/auth/providers"),
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });
}

function resolveSafeNextPath(): string | null {
  if (typeof window === "undefined") return null;
  const param = new URLSearchParams(window.location.search).get("next");
  if (param && param.startsWith("/") && !param.startsWith("//")) {
    return param;
  }
  return null;
}

export function usePasswordRegister(role: "passenger" | "captain" = "passenger") {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setTokens = useAuthStore((s) => s.setTokens);

  return useMutation({
    mutationFn: (payload: PasswordRegisterPayload) =>
      apiClient.post<AuthTokens>(`/auth/${role}/register`, payload),
    onSuccess: (data) => {
      setTokens(data);
      void syncExistingPushSubscription(data.user_type);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      toast.success("Account created! Welcome to Reisen.");
      const nextPath = resolveSafeNextPath();
      router.push(role === "captain" ? "/captain/profile" : nextPath || "/ride");
    },
    onError: (err) => {
      toast.error(
        "Sign up failed",
        extractApiErrorMessage(err, "Could not create your account. Please check your details.")
      );
    },
  });
}

export function usePasswordLogin(role: "passenger" | "captain" = "passenger") {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setTokens = useAuthStore((s) => s.setTokens);

  return useMutation({
    mutationFn: (payload: PasswordLoginPayload) =>
      apiClient.post<AuthTokens>(`/auth/${role}/login`, payload),
    onSuccess: (data) => {
      setTokens(data);
      void syncExistingPushSubscription(data.user_type);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      toast.success("Welcome back to Reisen!");
      let nextPath: string | null = null;
      if (typeof window !== "undefined") {
        const param = new URLSearchParams(window.location.search).get("next");
        if (param && param.startsWith("/") && !param.startsWith("//")) {
          nextPath = param;
        }
      }
      router.push(
        role === "captain"
          ? data.needs_mobile_number
            ? "/captain/profile"
            : "/captain"
          : nextPath || "/ride"
      );
    },
    onError: (err) => {
      toast.error(
        "Sign in failed",
        extractApiErrorMessage(err, "Invalid mobile/email or password.")
      );
    },
  });
}

export function useGoogleAuth(role: "passenger" | "captain" = "passenger") {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setTokens = useAuthStore((s) => s.setTokens);

  return useMutation({
    mutationFn: (payload: GoogleAuthPayload) =>
      apiClient.post<AuthTokens>(`/auth/${role}/google`, payload),
    onSuccess: (data) => {
      setTokens(data);
      void syncExistingPushSubscription(data.user_type);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      toast.success("Signed in with Google");
      const nextPath = resolveSafeNextPath();
      router.push(
        role === "captain"
          ? data.needs_mobile_number
            ? "/captain/profile"
            : "/captain"
          : nextPath || "/ride"
      );
    },
    onError: (err) => {
      toast.error(
        "Google Sign-In failed",
        extractApiErrorMessage(err, "Unable to sign in with Google. Please try again.")
      );
    },
  });
}

export function useRequestMobileOTP() {
  return useMutation({
    mutationFn: (payload: OTPRequestPayload) =>
      apiClient.post<{ message: string; dev_otp?: string | null }>(
        "/auth/me/request-mobile-otp",
        payload
      ),
    onSuccess: (data) => {
      toast.success(
        "Verification OTP sent",
        data.dev_otp
          ? `Development OTP: ${data.dev_otp}`
          : "Enter the 6-digit OTP sent to your mobile number."
      );
    },
    onError: (err) => {
      toast.error(
        "Failed to send OTP",
        extractApiErrorMessage(err, "Please check your mobile number and try again.")
      );
    },
  });
}

export function useVerifyMobileOTP() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: OTPVerifyPayload) =>
      apiClient.post<AuthenticatedMe>("/auth/me/verify-mobile-otp", payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["auth", "me"], updated);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      queryClient.invalidateQueries({ queryKey: ["passenger", "profile"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      toast.success("Mobile number verified!");
    },
    onError: (err) => {
      toast.error(
        "Invalid OTP",
        extractApiErrorMessage(err, "Please check the 6-digit code and try again.")
      );
    },
  });
}

export function useCompleteOnboarding() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CompleteOnboardingPayload) =>
      apiClient.post<AuthenticatedMe>("/auth/me/complete-onboarding", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      queryClient.invalidateQueries({ queryKey: ["passenger", "profile"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      toast.success("Mobile number saved!");
    },
    onError: (err) => {
      toast.error(
        "Could not save mobile number",
        extractApiErrorMessage(err, "Please check the 10-digit mobile number.")
      );
    },
  });
}

export function useSetPassword() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: SetPasswordPayload) =>
      apiClient.post<{ message: string }>("/auth/me/password", payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      toast.success("Password updated", data.message);
    },
    onError: (err) => {
      toast.error(
        "Could not save password",
        extractApiErrorMessage(err, "Please check your current and new passwords.")
      );
    },
  });
}

export function useRequestOTP(role: "passenger" | "captain" = "passenger") {
  return useMutation({
    mutationFn: (payload: OTPRequestPayload) =>
      apiClient.post<{ message: string; dev_otp?: string | null }>(
        `/auth/${role}/request-otp`,
        payload
      ),
    onSuccess: (data) => {
      toast.success(
        "OTP sent",
        data.dev_otp
          ? `Development OTP: ${data.dev_otp}`
          : "Check your WhatsApp or SMS for the 6-digit verification code."
      );
    },
    onError: (err) => {
      toast.error(
        "Failed to send OTP",
        extractApiErrorMessage(
          err,
          "Please verify your mobile number and try again."
        )
      );
    },
  });
}

export function useVerifyOTP(role: "passenger" | "captain" = "passenger") {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setTokens = useAuthStore((s) => s.setTokens);

  return useMutation({
    mutationFn: (payload: OTPVerifyPayload) =>
      apiClient.post<AuthTokens>(`/auth/${role}/verify-otp`, payload),
    onSuccess: (data) => {
      setTokens(data);
      void syncExistingPushSubscription(data.user_type);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      toast.success("Welcome to Reisen!");
      router.push(role === "captain" ? "/captain" : "/ride");
    },
    onError: (err) => {
      toast.error(
        "Verification failed",
        extractApiErrorMessage(err, "Please check the OTP code and try again.")
      );
    },
  });
}

export function useAdminLogin() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setTokens = useAuthStore((s) => s.setTokens);

  return useMutation({
    mutationFn: (payload: AdminLoginPayload) =>
      apiClient.post<AuthTokens>("/auth/admin/login", payload),
    onSuccess: (data) => {
      setTokens(data);
      queryClient.clear();
      toast.success("Signed in to Admin Portal");
      router.push("/admin");
    },
    onError: (err) => {
      toast.error(
        "Authentication failed",
        extractApiErrorMessage(err, "Invalid email or password.")
      );
    },
  });
}

export function useProviderLogin() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setTokens = useAuthStore((s) => s.setTokens);

  return useMutation({
    mutationFn: (payload: PasswordLoginPayload) =>
      apiClient.post<AuthTokens>("/auth/provider/login", payload),
    onSuccess: (data) => {
      setTokens(data);
      queryClient.clear();
      toast.success("Signed in to Partner Portal");
      router.push("/provider");
    },
    onError: (err) => {
      toast.error(
        "Partner Sign In failed",
        extractApiErrorMessage(err, "Invalid email/mobile or password.")
      );
    },
  });
}

export function useLogout() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const logout = useAuthStore((s) => s.logout);

  return async () => {
    const currentUserType = useAuthStore.getState().userType;
    const refreshToken = apiClient.getRefreshToken();
    const pushEndpoint = await getCurrentPushEndpoint();
    if (refreshToken) {
      try {
        await apiClient.post("/auth/logout", {
          refresh_token: refreshToken,
          ...(pushEndpoint ? { push_token: pushEndpoint } : {}),
        });
      } catch {
        // Ignore network/token errors during logout
      }
    }
    await unsubscribeLocalPushSubscription();
    logout();
    queryClient.clear();
    toast.info("Signed out");
    const onCaptainHost =
      typeof window !== "undefined" && isCaptainHostname(window.location.hostname);
    router.push(currentUserType === "captain" || onCaptainHost ? "/auth/captain" : "/");
  };
}
