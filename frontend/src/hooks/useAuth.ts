"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { apiClient } from "@/lib/api-client";
import { useAuthStore } from "@/store/authStore";
import {
  AdminLoginPayload,
  AuthTokens,
  OTPRequestPayload,
  OTPVerifyPayload,
} from "@/types/auth";
import { toast } from "@/components/ui/Toast";
import { extractApiErrorMessage } from "./useGeography";

export interface AuthenticatedMe {
  id: string;
  mobile_number: string;
  email?: string | null;
  full_name?: string | null;
  user_type: "passenger" | "captain" | "admin";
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
    enabled: enabled && Boolean(apiClient.getAccessToken()),
    retry: false,
    staleTime: 60 * 1000,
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
        extractApiErrorMessage(err, "Invalid credentials or TOTP code.")
      );
    },
  });
}

export function useLogout() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const logout = useAuthStore((s) => s.logout);

  return async () => {
    const refreshToken = apiClient.getRefreshToken();
    if (refreshToken) {
      try {
        await apiClient.post("/auth/logout", { refresh_token: refreshToken });
      } catch {
        // Ignore network/token errors during logout
      }
    }
    logout();
    queryClient.clear();
    toast.info("Signed out");
    router.push("/");
  };
}
