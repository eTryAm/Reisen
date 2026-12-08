"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import {
  AdminDashboardStats,
  Captain,
  PaginatedResponse,
  Ride,
} from "@/types";
import { toast } from "@/components/ui/Toast";
import { extractApiErrorMessage } from "./useGeography";

export * from "./useGeography";

export function useAdminDashboardStats(cityId?: string) {
  return useQuery({
    queryKey: ["admin", "stats", cityId],
    queryFn: () =>
      apiClient.get<AdminDashboardStats>("/admin/dashboard/stats", {
        city_id: cityId,
      }),
    refetchInterval: 30000,
  });
}

export function useAdminCaptains(params?: {
  status?: string;
  city_id?: string;
  search?: string;
  skip?: number;
  limit?: number;
}) {
  return useQuery({
    queryKey: ["admin", "captains", params],
    queryFn: async () => {
      const res = await apiClient.get<Captain[] | PaginatedResponse<Captain>>(
        "/admin/captains",
        params
      );
      return Array.isArray(res) ? res : res.items;
    },
    retry: 1,
  });
}

export function useApproveCaptain() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (captainId: string) =>
      apiClient.post<Captain>(`/admin/captains/${captainId}/approve`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
      toast.success("Captain approved");
    },
    onError: (err) => {
      toast.error("Failed to approve captain", extractApiErrorMessage(err));
    },
  });
}

export function useRejectCaptain() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ captainId, reason }: { captainId: string; reason: string }) =>
      apiClient.post<Captain>(`/admin/captains/${captainId}/reject`, { reason }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
      toast.success("Captain rejected");
    },
    onError: (err) => {
      toast.error("Failed to reject captain", extractApiErrorMessage(err));
    },
  });
}

export function useSuspendCaptain() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (captainId: string) =>
      apiClient.post<Captain>(`/admin/captains/${captainId}/suspend`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
      toast.info("Captain suspended");
    },
    onError: (err) => {
      toast.error("Failed to suspend captain", extractApiErrorMessage(err));
    },
  });
}

export function useReviewCaptainDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      captainId,
      docId,
      status,
      rejection_reason,
    }: {
      captainId: string;
      docId: string;
      status: "approved" | "rejected";
      rejection_reason?: string;
    }) =>
      apiClient.post(`/admin/captains/${captainId}/documents/${docId}/review`, {
        status,
        ...(rejection_reason ? { rejection_reason } : {}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
      toast.success("Document review saved");
    },
    onError: (err) => {
      toast.error("Failed to review document", extractApiErrorMessage(err));
    },
  });
}

export function useReviewCaptainVehicle() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      captainId,
      vehicleId,
      status,
      rejection_reason,
    }: {
      captainId: string;
      vehicleId: string;
      status: "approved" | "rejected";
      rejection_reason?: string;
    }) =>
      apiClient.post<Captain>(
        `/admin/captains/${captainId}/vehicles/${vehicleId}/review`,
        {
          status,
          ...(rejection_reason ? { rejection_reason } : {}),
        }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
      toast.success("Vehicle category review saved");
    },
    onError: (err) => {
      toast.error("Failed to review vehicle", extractApiErrorMessage(err));
    },
  });
}

export function useAdminLiveRides(
  cityId?: string,
  vehicleCategorySlug?: string
) {
  return useQuery({
    queryKey: ["admin", "rides", "live", cityId, vehicleCategorySlug || "all"],
    queryFn: () =>
      apiClient.get<PaginatedResponse<Ride>>("/admin/rides/live", {
        city_id: cityId,
        ...(vehicleCategorySlug && vehicleCategorySlug !== "all"
          ? { vehicle_category_slug: vehicleCategorySlug }
          : {}),
      }),
    refetchInterval: 5000,
  });
}

export function useAdminAllRides(params?: {
  cityId?: string;
  vehicleCategorySlug?: string;
  statusFilter?: string;
  page?: number;
  size?: number;
}) {
  return useQuery({
    queryKey: ["admin", "rides", "all", params],
    queryFn: () =>
      apiClient.get<PaginatedResponse<Ride>>("/admin/rides", {
        ...(params?.cityId ? { city_id: params.cityId } : {}),
        ...(params?.vehicleCategorySlug && params.vehicleCategorySlug !== "all"
          ? { vehicle_category_slug: params.vehicleCategorySlug }
          : {}),
        ...(params?.statusFilter && params.statusFilter !== "all"
          ? { status_filter: params.statusFilter }
          : {}),
        page: params?.page ?? 1,
        size: params?.size ?? 20,
      }),
    retry: 1,
  });
}
