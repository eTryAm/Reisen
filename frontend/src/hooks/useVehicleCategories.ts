"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { toast } from "@/components/ui/Toast";
import { VehicleCategory, VehicleCategoryAvailabilityRule } from "@/types";

export function usePublicVehicleCategories(
  cityId?: string | null,
  zoneId?: string | null
) {
  return useQuery({
    queryKey: ["vehicle-categories", "public", cityId || "all", zoneId || "all"],
    queryFn: () =>
      apiClient.get<VehicleCategory[]>("/vehicle-categories", {
        ...(cityId ? { city_id: cityId } : {}),
        ...(zoneId ? { zone_id: zoneId } : {}),
      }),
    staleTime: 60 * 1000,
    retry: 1,
  });
}

export function useAdminVehicleCategories(cityId?: string | null) {
  return useQuery({
    queryKey: ["vehicle-categories", "admin", cityId || "all"],
    queryFn: () =>
      apiClient.get<VehicleCategory[]>("/vehicle-categories/admin", {
        ...(cityId ? { city_id: cityId } : {}),
      }),
    retry: 1,
  });
}

export function useCreateVehicleCategory() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      slug: string;
      name: string;
      display_name?: string;
      tagline?: string | null;
      description?: string | null;
      icon_key?: string;
      capacity?: number;
      is_active?: boolean;
      is_coming_soon?: boolean;
      is_booking_enabled?: boolean;
      sort_order?: number;
    }) => apiClient.post<VehicleCategory>("/vehicle-categories/admin", payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["vehicle-categories"] });
      toast.success(`Vehicle category "${created.display_name}" created`);
    },
    onError: (err) => {
      toast.error("Failed to create category", extractApiErrorMessage(err));
    },
  });
}

export function useUpdateVehicleCategory() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      categoryId,
      payload,
    }: {
      categoryId: string;
      payload: Partial<{
        name: string;
        display_name: string;
        tagline: string | null;
        description: string | null;
        icon_key: string;
        capacity: number;
        is_active: boolean;
        is_coming_soon: boolean;
        is_booking_enabled: boolean;
        sort_order: number;
      }>;
    }) =>
      apiClient.put<VehicleCategory>(
        `/vehicle-categories/admin/${categoryId}`,
        payload
      ),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["vehicle-categories"] });
      toast.success(`Updated "${updated.display_name}"`);
    },
    onError: (err) => {
      toast.error("Failed to update category", extractApiErrorMessage(err));
    },
  });
}

export function useCategoryAvailabilityRules(
  cityId?: string | null,
  vehicleCategoryId?: string | null
) {
  return useQuery({
    queryKey: [
      "vehicle-categories",
      "availability",
      cityId || "all",
      vehicleCategoryId || "all",
    ],
    queryFn: () =>
      apiClient.get<VehicleCategoryAvailabilityRule[]>(
        "/vehicle-categories/admin/availability",
        {
          ...(cityId ? { city_id: cityId } : {}),
          ...(vehicleCategoryId
            ? { vehicle_category_id: vehicleCategoryId }
            : {}),
        }
      ),
    retry: 1,
  });
}

export function useUpsertCategoryAreaAvailability() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      categoryId,
      payload,
    }: {
      categoryId: string;
      payload: {
        city_id: string;
        zone_id?: string | null;
        is_available: boolean;
        notes?: string | null;
      };
    }) =>
      apiClient.put<VehicleCategoryAvailabilityRule>(
        `/vehicle-categories/admin/${categoryId}/availability`,
        payload
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["vehicle-categories"] });
      toast.success("Area availability rule saved");
    },
    onError: (err) => {
      toast.error("Failed to save area rule", extractApiErrorMessage(err));
    },
  });
}
