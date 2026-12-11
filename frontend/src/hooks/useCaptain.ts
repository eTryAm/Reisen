"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { prepareDocumentUploadFile } from "@/lib/image-upload";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  CaptainActiveRide,
  CaptainDetail,
  CaptainDocument,
  CaptainEarningsSummary,
  CaptainRideHistoryItem,
  CaptainRideOffer,
  CaptainVehicle,
  CaptainWeeklyDispatchOverview,
  PaginatedResponse,
  WeeklyDispatchItem,
} from "@/types";
import { toast } from "@/components/ui/Toast";

export function useCaptainProfile(enabled = true) {
  return useQuery({
    queryKey: ["captain", "profile"],
    queryFn: () => apiClient.get<CaptainDetail>("/captains/me"),
    enabled,
    retry: 1,
  });
}

export function useUpdateCaptainProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      full_name?: string | null;
      email?: string | null;
      mobile_number?: string | null;
      city_id?: string | null;
    }) => apiClient.put<CaptainDetail>("/captains/me", payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["captain", "profile"], updated);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      toast.success("Captain profile updated");
    },
    onError: (err) => {
      toast.error("Failed to update profile", extractApiErrorMessage(err));
    },
  });
}

export function useUpsertCaptainVehicle() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      registration_number: string;
      make: string;
      model: string;
      color: string;
      year: number;
      vehicle_type?: string;
      vehicle_category_id?: string | null;
      vehicle_category_slug?: string | null;
    }) => apiClient.post<CaptainVehicle>("/captains/me/vehicle", payload),
    onSuccess: (veh) => {
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      if (veh.approval_status === "pending_verification") {
        toast.info(
          "Vehicle saved & submitted",
          "Admin verification is required before activating this category."
        );
      } else {
        toast.success("Vehicle details saved");
      }
    },
    onError: (err) => {
      toast.error("Failed to save vehicle", extractApiErrorMessage(err));
    },
  });
}

export function useActivateCaptainVehicle() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (vehicleId: string) =>
      apiClient.post<CaptainDetail>(
        `/captains/me/vehicles/${vehicleId}/activate`
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["captain", "profile"], updated);
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      toast.success("Active operating vehicle switched");
    },
    onError: (err) => {
      toast.error("Could not switch vehicle", extractApiErrorMessage(err));
    },
  });
}

export function useToggleCaptainAvailability() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      is_online: boolean;
      latitude?: number;
      longitude?: number;
    }) => apiClient.patch<CaptainDetail>("/captains/me/availability", payload),
    onSuccess: (data) => {
      queryClient.setQueryData(["captain", "profile"], data);
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      toast.success(
        data.is_online ? "You are now online" : "You are now offline"
      );
    },
    onError: (err) => {
      toast.error("Cannot change availability", extractApiErrorMessage(err));
    },
  });
}

export function useUpdateCaptainLocation() {
  return useMutation({
    mutationFn: (payload: {
      latitude: number;
      longitude: number;
      accuracy_meters?: number;
      ride_id?: string | null;
    }) => apiClient.post("/captains/me/location", payload),
  });
}

export function useCaptainOffers(enabled: boolean) {
  return useQuery({
    queryKey: ["captain", "offers"],
    queryFn: () => apiClient.get<CaptainRideOffer[]>("/captains/me/offers"),
    enabled,
    staleTime: 0,
    refetchInterval: enabled ? 4000 : false,
    retry: 1,
  });
}

export function useCaptainActiveRide() {
  return useQuery({
    queryKey: ["captain", "active-ride"],
    queryFn: () =>
      apiClient.get<CaptainActiveRide | null>("/captains/me/rides/active"),
    staleTime: 0,
    refetchInterval: (query) => (query.state.data ? 4000 : false),
    retry: 1,
  });
}

export function useAcceptRideOffer() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) =>
      apiClient.post<CaptainActiveRide>(
        `/captains/me/rides/${requestId}/accept`
      ),
    onSuccess: (activeRide) => {
      queryClient.setQueryData(["captain", "active-ride"], activeRide);
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      toast.success("Ride accepted!", "Head to the pickup location.");
    },
    onError: (err) => {
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      toast.error("Could not accept ride", extractApiErrorMessage(err));
    },
  });
}

export function useDeclineRideOffer() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (requestId: string) =>
      apiClient.post(`/captains/me/rides/${requestId}/decline`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      toast.info("Ride offer declined");
    },
    onError: (err) => {
      toast.error("Failed to decline offer", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainRideArriving() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (rideOrRequestId: string) =>
      apiClient.post<CaptainActiveRide>(
        `/captains/me/rides/${rideOrRequestId}/arriving`
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["captain", "active-ride"], updated);
      toast.success("Status updated: On the way to pickup");
    },
    onError: (err) => {
      toast.error("Failed to update status", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainRideArrived() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (rideOrRequestId: string) =>
      apiClient.post<CaptainActiveRide>(
        `/captains/me/rides/${rideOrRequestId}/arrived`
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["captain", "active-ride"], updated);
      toast.success("Marked arrived at pickup", "Ask passenger for 4-digit PIN.");
    },
    onError: (err) => {
      toast.error("Failed to update status", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainRideStart() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      rideOrRequestId,
      otp,
    }: {
      rideOrRequestId: string;
      otp: string;
    }) =>
      apiClient.post<CaptainActiveRide>(
        `/captains/me/rides/${rideOrRequestId}/start`,
        { otp }
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["captain", "active-ride"], updated);
      toast.success("PIN verified — ride started!");
    },
    onError: (err) => {
      toast.error("Invalid Start-Ride PIN", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainRideComplete() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      rideOrRequestId,
      actualDistanceKm,
    }: {
      rideOrRequestId: string;
      actualDistanceKm?: number;
    }) =>
      apiClient.post<CaptainActiveRide>(
        `/captains/me/rides/${rideOrRequestId}/complete`,
        actualDistanceKm !== undefined
          ? { actual_distance_km: actualDistanceKm }
          : {}
      ),
    onSuccess: () => {
      queryClient.setQueryData(["captain", "active-ride"], null);
      queryClient.invalidateQueries({ queryKey: ["captain", "rides"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "earnings"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      toast.success("Ride completed!", "Earnings and ledger updated.");
    },
    onError: (err) => {
      toast.error("Could not complete ride", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainRideCancel() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      rideOrRequestId,
      reason,
    }: {
      rideOrRequestId: string;
      reason?: string;
    }) =>
      apiClient.post(
        `/captains/me/rides/${rideOrRequestId}/cancel`,
        reason ? { reason } : {}
      ),
    onSuccess: () => {
      queryClient.setQueryData(["captain", "active-ride"], null);
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "rides"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      toast.info("Ride cancelled");
    },
    onError: (err) => {
      toast.error("Could not cancel ride", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainEarnings() {
  return useQuery({
    queryKey: ["captain", "earnings"],
    queryFn: () => apiClient.get<CaptainEarningsSummary>("/captains/me/earnings"),
    retry: 1,
  });
}

export function useCaptainRides(page = 1, size = 10) {
  return useQuery({
    queryKey: ["captain", "rides", page, size],
    queryFn: () =>
      apiClient.get<PaginatedResponse<CaptainRideHistoryItem>>(
        "/captains/me/rides",
        { page, size }
      ),
    retry: 1,
  });
}

export function useCaptainDocuments() {
  return useQuery({
    queryKey: ["captain", "documents"],
    queryFn: () => apiClient.get<CaptainDocument[]>("/captains/me/documents"),
    retry: 1,
  });
}

export function useUploadCaptainDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      documentType,
      file,
    }: {
      documentType: string;
      file: File;
    }) => {
      const preparedFile = await prepareDocumentUploadFile(file);
      const formData = new FormData();
      formData.append("document_type", documentType);
      formData.append("file", preparedFile, preparedFile.name);
      return apiClient.postForm<CaptainDocument>(
        "/captains/me/documents",
        formData
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["captain", "documents"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      toast.success("Document uploaded for review");
    },
    onError: (err) => {
      toast.error("Upload failed", extractApiErrorMessage(err));
    },
  });
}

export function useCaptainWeeklyDispatch() {
  return useQuery({
    queryKey: ["captain", "weekly-dispatch"],
    queryFn: () =>
      apiClient.get<CaptainWeeklyDispatchOverview>("/captains/me/weekly-dispatch"),
    retry: 1,
  });
}

export function useSubmitCaptainWeeklyDispatch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: {
      paidConfirmed: boolean;
      utrReference: string;
      expectedAmountPaise: number;
      captainNote?: string;
      proofFile?: File | null;
    }) => {
      const formData = new FormData();
      formData.append("paid_confirmed", String(payload.paidConfirmed));
      formData.append("utr_reference", payload.utrReference.trim());
      formData.append("expected_amount_paise", String(payload.expectedAmountPaise));
      if (payload.captainNote && payload.captainNote.trim()) {
        formData.append("captain_note", payload.captainNote.trim());
      }
      if (payload.proofFile) {
        const preparedProof = await prepareDocumentUploadFile(payload.proofFile);
        formData.append("proof_file", preparedProof, preparedProof.name);
      }
      return apiClient.postForm<WeeklyDispatchItem>(
        "/captains/me/weekly-dispatch/submit",
        formData
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["captain", "weekly-dispatch"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "earnings"] });
      toast.success(
        "Payment submitted for approval",
        "Admin will verify your UTR and mark this week's dispatch done."
      );
    },
    onError: (err) => {
      queryClient.invalidateQueries({ queryKey: ["captain", "weekly-dispatch"] });
      toast.error("Submission failed", extractApiErrorMessage(err));
    },
  });
}

export function useSaveCaptainKycDeclaration() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      has_driving_license: boolean;
      no_license_sanction?: string | null;
      no_license_statement?: string | null;
      no_license_declaration_accepted?: boolean;
      kyc_declaration_accepted: boolean;
    }) => apiClient.put<CaptainDetail>("/captains/me/kyc-declaration", payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["captain", "profile"], updated);
      queryClient.invalidateQueries({ queryKey: ["captain", "documents"] });
      toast.success(
        "KYC Declaration saved",
        "Your identity documents and legal declaration are ready for Admin verification."
      );
    },
    onError: (err) => {
      toast.error("Could not save declaration", extractApiErrorMessage(err));
    },
  });
}
