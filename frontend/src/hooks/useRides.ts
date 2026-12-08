"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  ActiveRideRequest,
  MultiCategoryRideEstimatesResponse,
  PaginatedResponse,
  PassengerRideItem,
  Ride,
  RideEstimate,
  RideReceipt,
} from "@/types";
import { toast } from "@/components/ui/Toast";

export interface FareEstimatePayload {
  pickup_latitude: number;
  pickup_longitude: number;
  destination_latitude: number;
  destination_longitude: number;
  promo_code?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category?: string | null;
}

export interface CreateRidePayload {
  pickup_latitude: number;
  pickup_longitude: number;
  pickup_address: string;
  destination_latitude: number;
  destination_longitude: number;
  destination_address: string;
  promo_code?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category?: string | null;
}

export function useFareEstimate() {
  return useMutation({
    mutationFn: (payload: FareEstimatePayload) =>
      apiClient.post<RideEstimate>("/rides/estimate", payload),
  });
}

export function useMultiCategoryEstimates() {
  return useMutation({
    mutationFn: (payload: FareEstimatePayload) =>
      apiClient.post<MultiCategoryRideEstimatesResponse>(
        "/rides/estimates",
        payload
      ),
  });
}

export function useCreateRide() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateRidePayload) =>
      apiClient.post<ActiveRideRequest>("/rides/request", payload),
    onSuccess: (created) => {
      queryClient.setQueryData(["rides", "active"], created);
      queryClient.invalidateQueries({ queryKey: ["rides"] });
      queryClient.invalidateQueries({
        queryKey: ["passenger", "recent-searches"],
      });
      toast.success("Ride requested!", "Looking for nearby verified captains...");
    },
    onError: (err) => {
      toast.error("Could not book ride", extractApiErrorMessage(err));
    },
  });
}

export function useActiveRideRequest() {
  return useQuery({
    queryKey: ["rides", "active"],
    queryFn: () =>
      apiClient.get<ActiveRideRequest | null>("/rides/requests/active"),
    staleTime: 0,
    refetchInterval: (query) => (query.state.data ? 3000 : false),
    retry: 1,
  });
}

export function useCancelRide() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      rideOrRequestId,
      reason,
    }: {
      rideOrRequestId: string;
      reason?: string;
    }) =>
      apiClient.post<{
        message: string;
        request_id: string;
        ride_id?: string | null;
        status: string;
      }>(`/rides/${rideOrRequestId}/cancel`, reason ? { reason } : {}),
    onSuccess: () => {
      queryClient.setQueryData(["rides", "active"], null);
      queryClient.invalidateQueries({ queryKey: ["rides"] });
      toast.info("Ride cancelled");
    },
    onError: (err) => {
      toast.error("Could not cancel ride", extractApiErrorMessage(err));
    },
  });
}

export function useRideStatus(rideId?: string) {
  return useQuery({
    queryKey: ["ride", rideId],
    queryFn: () => apiClient.get<Ride>(`/rides/${rideId}`),
    enabled: !!rideId,
    refetchInterval: 5000,
  });
}

export function useRideHistory(
  page = 1,
  size = 10,
  statusFilter: "all" | "active" | "completed" | "cancelled" = "all"
) {
  return useQuery({
    queryKey: ["rides", "history", page, size, statusFilter],
    queryFn: () =>
      apiClient.get<PaginatedResponse<PassengerRideItem>>("/rides/history", {
        page,
        size,
        ...(statusFilter !== "all" ? { status_filter: statusFilter } : {}),
      }),
    retry: 1,
  });
}

export function useRideReceipt(rideOrRequestId?: string | null) {
  return useQuery({
    queryKey: ["rides", "receipt", rideOrRequestId],
    queryFn: () =>
      apiClient.get<RideReceipt>(`/rides/${rideOrRequestId}/receipt`),
    enabled: !!rideOrRequestId,
    retry: 1,
  });
}

export function useRateRide() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      rideOrRequestId,
      score,
      comment,
    }: {
      rideOrRequestId: string;
      score: number;
      comment?: string;
    }) =>
      apiClient.post(`/rides/${rideOrRequestId}/rate`, {
        score,
        ...(comment ? { comment } : {}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["rides"] });
      toast.success("Thank you for your feedback!");
    },
    onError: (err) => {
      toast.error("Could not submit rating", extractApiErrorMessage(err));
    },
  });
}
