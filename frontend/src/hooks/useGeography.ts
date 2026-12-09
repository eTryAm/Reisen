"use client";

import { AxiosError } from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import {
  AdminRoleSummary,
  City,
  CityAdminAssignment,
  CityPerformance,
  CityPricing,
  CitySettings,
  CommissionConfiguration,
  ComplianceRecord,
  CoverageCheckResult,
  FareConfiguration,
  ServiceZone,
  TripGeographyValidation,
  User,
  ZoneCaptainAvailability,
  ZoneType,
} from "@/types";
import { toast } from "@/components/ui/Toast";

export function extractApiErrorMessage(
  err: unknown,
  fallback = "Request failed. Please try again."
): string {
  if (err instanceof AxiosError) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map((item: { msg?: string; loc?: unknown[] }) => {
          const field = Array.isArray(item.loc)
            ? item.loc[item.loc.length - 1]
            : "";
          return field ? `${String(field)}: ${item.msg || "invalid"}` : item.msg;
        })
        .filter(Boolean)
        .join("; ");
    }
    if (detail && typeof detail === "object" && "message" in detail) {
      return String((detail as { message: unknown }).message);
    }
    if (err.response?.status === 403) {
      return "Forbidden: you do not have access to this city or action.";
    }
    if (err.response?.status === 401) {
      return "Unauthorized: please sign in as an administrator.";
    }
    if (err.code === "ECONNABORTED") {
      return "Request timed out while waiting for the server. If the server was waking up, please try again.";
    }
    if (err.message) return err.message;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

// ============================================================================
// Cities & Operational Authorization
// ============================================================================

export function useAdminCities() {
  return useQuery({
    queryKey: ["admin", "cities"],
    queryFn: () => apiClient.get<City[]>("/admin/cities"),
    retry: 1,
  });
}

export interface CreateCityPayload {
  name: string;
  state: string;
  country?: string;
  slug: string;
  timezone: string;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
}

export function useCreateCity() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateCityPayload) =>
      apiClient.post<City>("/admin/cities", payload),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      toast.success(
        `${city.name} created`,
        "Complete the 7 compliance checks before authorizing operations."
      );
    },
    onError: (err) => {
      toast.error("Failed to create city", extractApiErrorMessage(err));
    },
  });
}

export interface QuickLaunchCityPayload {
  name: string;
  state: string;
  slug?: string;
  center_latitude?: number | null;
  center_longitude?: number | null;
  radius_km?: number;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
}

export function useQuickLaunchCity() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: QuickLaunchCityPayload) =>
      apiClient.post<City>("/cities/quick-launch", payload),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["public", "zones"] });
      toast.success(
        `${city.name} launched & live!`,
        "City, metro-wide zone coverage, and default bike fares are active."
      );
    },
    onError: (err) => {
      toast.error("Quick launch failed", extractApiErrorMessage(err));
    },
  });
}

export function useLaunchPresetCities() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => apiClient.post<City[]>("/cities/launch-presets"),
    onSuccess: (cities) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["public", "zones"] });
      toast.success(
        `${cities.length} operating hubs active`,
        "Captains and passengers can now select and ride in all launched hubs."
      );
    },
    onError: (err) => {
      toast.error("Failed to launch preset hubs", extractApiErrorMessage(err));
    },
  });
}

export function useQuickApproveCompliance() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (cityId: string) =>
      apiClient.post<City>(`/cities/${cityId}/quick-approve-compliance`),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", city.id, "compliance"],
      });
      toast.success(`${city.name} authorized & activated`);
    },
    onError: (err) => {
      toast.error("Quick approval failed", extractApiErrorMessage(err));
    },
  });
}

export function useAutoMetroZone() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      radiusKm = 35,
    }: {
      cityId: string;
      radiusKm?: number;
    }) =>
      apiClient.post<City>(`/cities/${cityId}/auto-metro-zone`, {
        radius_km: radiusKm,
      }),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["public", "zones"] });
      toast.success(
        `${city.name} metro zone added`,
        "Rides across the entire metro radius are now serviceable."
      );
    },
    onError: (err) => {
      toast.error("Failed to create metro zone", extractApiErrorMessage(err));
    },
  });
}

export interface UpdateCityPayload {
  name?: string;
  state?: string;
  country?: string;
  timezone?: string;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
  is_active?: boolean;
}

export function useUpdateCity() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      payload,
    }: {
      cityId: string;
      payload: UpdateCityPayload;
    }) => apiClient.put<City>(`/cities/${cityId}`, payload),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", city.id, "performance"],
      });
      toast.success(`${city.name} updated`);
    },
    onError: (err) => {
      toast.error("Failed to update city", extractApiErrorMessage(err));
    },
  });
}

export function useActivateCity() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (cityId: string) =>
      apiClient.post<City>(`/cities/${cityId}/activate`),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      toast.success(`${city.name} is now active`);
    },
    onError: (err) => {
      toast.error("Cannot activate city", extractApiErrorMessage(err));
    },
  });
}

export function useDeactivateCity() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (cityId: string) =>
      apiClient.post<City>(`/cities/${cityId}/deactivate`),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      toast.info(`${city.name} paused`);
    },
    onError: (err) => {
      toast.error("Cannot deactivate city", extractApiErrorMessage(err));
    },
  });
}

export function useAuthorizeCity() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      activate = false,
    }: {
      cityId: string;
      activate?: boolean;
    }) =>
      apiClient.post<City>(`/cities/${cityId}/authorize`, {
        activate,
      }),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", city.id, "compliance"],
      });
      toast.success(
        `${city.name} operationally authorized`,
        city.is_active
          ? "City is now authorized and live."
          : "You can now activate the city for public rides."
      );
    },
    onError: (err) => {
      toast.error("Authorization blocked", extractApiErrorMessage(err));
    },
  });
}

export function useRevokeCityAuthorization() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (cityId: string) =>
      apiClient.post<City>(`/cities/${cityId}/revoke-authorization`),
    onSuccess: (city) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cities"] });
      toast.warning(
        `Authorization revoked for ${city.name}`,
        "City has been deactivated immediately."
      );
    },
    onError: (err) => {
      toast.error("Failed to revoke authorization", extractApiErrorMessage(err));
    },
  });
}

export function useCityPerformance(cityId?: string | null) {
  return useQuery({
    queryKey: ["admin", "city", cityId, "performance"],
    queryFn: () =>
      apiClient.get<CityPerformance>(`/cities/${cityId}/performance`),
    enabled: !!cityId,
    retry: 1,
  });
}

// ============================================================================
// Compliance Checklist
// ============================================================================

export function useCityCompliance(cityId?: string | null) {
  return useQuery({
    queryKey: ["admin", "city", cityId, "compliance"],
    queryFn: () =>
      apiClient.get<ComplianceRecord[]>(`/cities/${cityId}/compliance`),
    enabled: !!cityId,
    retry: 1,
  });
}

export interface CreateCompliancePayload {
  record_type: string;
  title: string;
  description?: string | null;
  is_required?: boolean;
  is_compliant?: boolean;
  document_reference?: string | null;
  document_url?: string | null;
  approved_at?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  notes?: string | null;
}

export function useCreateComplianceRecord() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      payload,
    }: {
      cityId: string;
      payload: CreateCompliancePayload;
    }) =>
      apiClient.post<ComplianceRecord>(
        `/cities/${cityId}/compliance`,
        payload
      ),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "compliance"],
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      toast.success("Compliance check added");
    },
    onError: (err) => {
      toast.error("Failed to add compliance check", extractApiErrorMessage(err));
    },
  });
}

export interface UpdateCompliancePayload {
  title?: string;
  description?: string | null;
  is_required?: boolean;
  is_compliant?: boolean;
  document_reference?: string | null;
  document_url?: string | null;
  approved_at?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  notes?: string | null;
}

export function useUpdateComplianceRecord() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      recordId,
      payload,
    }: {
      cityId: string;
      recordId: string;
      payload: UpdateCompliancePayload;
    }) =>
      apiClient.put<ComplianceRecord>(
        `/cities/${cityId}/compliance/${recordId}`,
        payload
      ),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "compliance"],
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      toast.success("Compliance record updated");
    },
    onError: (err) => {
      toast.error(
        "Failed to update compliance record",
        extractApiErrorMessage(err)
      );
    },
  });
}

// ============================================================================
// City Settings & Pricing
// ============================================================================

export function useCitySettings(cityId?: string | null) {
  return useQuery({
    queryKey: ["admin", "city", cityId, "settings"],
    queryFn: () => apiClient.get<CitySettings>(`/cities/${cityId}/settings`),
    enabled: !!cityId,
    retry: 1,
  });
}

export function useUpdateCitySettings() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      payload,
    }: {
      cityId: string;
      payload: Partial<Omit<CitySettings, "id" | "city_id">>;
    }) => apiClient.put<CitySettings>(`/cities/${cityId}/settings`, payload),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "settings"],
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      toast.success("City settings saved");
    },
    onError: (err) => {
      toast.error("Failed to save settings", extractApiErrorMessage(err));
    },
  });
}

export function useCityPricing(
  cityId?: string | null,
  vehicleCategorySlug?: string | null
) {
  return useQuery({
    queryKey: [
      "admin",
      "city",
      cityId,
      "pricing",
      vehicleCategorySlug || "all",
    ],
    queryFn: () =>
      apiClient.get<CityPricing>(`/cities/${cityId}/pricing`, {
        ...(vehicleCategorySlug ? { vehicle_category_slug: vehicleCategorySlug } : {}),
      }),
    enabled: !!cityId,
    retry: 1,
  });
}

export interface FarePolicyPayload {
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string | null;
  name: string;
  base_fare_paise: number;
  per_km_fare_paise: number;
  per_minute_fare_paise?: number;
  booking_fee_paise?: number;
  minimum_fare_paise: number;
  min_distance_km?: number;
  waiting_charge_per_min_paise: number;
  cancellation_charge_paise: number;
  free_waiting_minutes: number;
  rounding_unit_paise?: number;
  surge_multiplier?: number;
}

export function useUpdateCityFarePolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      payload,
    }: {
      cityId: string;
      payload: FarePolicyPayload;
    }) =>
      apiClient.put<FareConfiguration>(
        `/cities/${cityId}/fare-policy`,
        payload
      ),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "pricing"],
      });
      toast.success("City fare policy updated (new version created)");
    },
    onError: (err) => {
      toast.error("Failed to update fare policy", extractApiErrorMessage(err));
    },
  });
}

export interface CommissionPolicyPayload {
  commission_rate_percent: number;
  minimum_commission_paise: number;
}

export function useUpdateCityCommissionPolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      payload,
    }: {
      cityId: string;
      payload: CommissionPolicyPayload;
    }) =>
      apiClient.put<CommissionConfiguration>(
        `/cities/${cityId}/commission-policy`,
        payload
      ),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "pricing"],
      });
      toast.success("Commission policy updated (new version created)");
    },
    onError: (err) => {
      toast.error(
        "Failed to update commission policy",
        extractApiErrorMessage(err)
      );
    },
  });
}

// ============================================================================
// City Admins Assignment
// ============================================================================

export function useCityAdmins(cityId?: string | null) {
  return useQuery({
    queryKey: ["admin", "city", cityId, "admins"],
    queryFn: () =>
      apiClient.get<CityAdminAssignment[]>(`/cities/${cityId}/admins`),
    enabled: !!cityId,
    retry: 1,
  });
}

export function useAdminRoles() {
  return useQuery({
    queryKey: ["admin", "roles"],
    queryFn: () => apiClient.get<AdminRoleSummary[]>("/admin/roles"),
    retry: 1,
  });
}

export function useAdminUsers() {
  return useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => apiClient.get<User[]>("/admin/users"),
    retry: 1,
  });
}

export function useAssignCityAdmin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      cityId,
      payload,
    }: {
      cityId: string;
      payload: { user_id?: string; email?: string; role_name?: string };
    }) =>
      apiClient.post<CityAdminAssignment>(`/cities/${cityId}/admins`, payload),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "admins"],
      });
      toast.success("City admin assigned");
    },
    onError: (err) => {
      toast.error("Failed to assign city admin", extractApiErrorMessage(err));
    },
  });
}

export function useRevokeCityAdmin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ cityId, userId }: { cityId: string; userId: string }) =>
      apiClient.delete<{ message?: string }>(
        `/cities/${cityId}/admins/${userId}`
      ),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "city", vars.cityId, "admins"],
      });
      toast.info("City admin access revoked");
    },
    onError: (err) => {
      toast.error("Failed to revoke access", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Service Zones & PostGIS Geo Validation
// ============================================================================

export function useZones(cityId?: string | null) {
  return useQuery({
    queryKey: ["admin", "zones", cityId || "all"],
    queryFn: () =>
      apiClient.get<ServiceZone[]>(
        "/zones",
        cityId ? { city_id: cityId } : undefined
      ),
    retry: 1,
  });
}

export interface CreateZonePayload {
  city_id: string;
  name: string;
  slug: string;
  description?: string | null;
  zone_type: ZoneType;
  allows_pickup: boolean;
  allows_dropoff: boolean;
  is_active?: boolean;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
  coordinates?: number[][] | null;
}

export function useCreateZone() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateZonePayload) =>
      apiClient.post<ServiceZone>("/zones", payload),
    onSuccess: (zone) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["public", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      queryClient.invalidateQueries({
        queryKey: ["admin", "zones", "availability"],
      });
      toast.success(`Service zone "${zone.name}" created`);
    },
    onError: (err) => {
      toast.error("Failed to create zone", extractApiErrorMessage(err));
    },
  });
}

export interface UpdateZonePayload {
  name?: string;
  slug?: string;
  description?: string | null;
  is_active?: boolean;
  allows_pickup?: boolean;
  allows_dropoff?: boolean;
  zone_type?: ZoneType;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
  coordinates?: number[][] | null;
}

export function useUpdateZone() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      zoneId,
      payload,
    }: {
      zoneId: string;
      payload: UpdateZonePayload;
    }) => apiClient.put<ServiceZone>(`/zones/${zoneId}`, payload),
    onSuccess: (zone) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["public", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      toast.success(`Zone "${zone.name}" updated`);
    },
    onError: (err) => {
      toast.error("Failed to update zone", extractApiErrorMessage(err));
    },
  });
}

export function useDeleteZone() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (zoneId: string) =>
      apiClient.delete<{ message?: string }>(`/zones/${zoneId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["public", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "cities"] });
      queryClient.invalidateQueries({ queryKey: ["public", "service-cities"] });
      toast.info("Service zone deleted");
    },
    onError: (err) => {
      toast.error("Failed to delete zone", extractApiErrorMessage(err));
    },
  });
}

export function useZoneCaptainAvailability(cityId?: string | null) {
  return useQuery({
    queryKey: ["admin", "zones", "availability", cityId || "all"],
    queryFn: () =>
      apiClient.get<ZoneCaptainAvailability[]>(
        "/zones/captain-availability",
        cityId ? { city_id: cityId } : undefined
      ),
    enabled: !!cityId,
    refetchInterval: 15000,
    retry: 1,
  });
}

export function useCheckCoverage() {
  return useMutation({
    mutationFn: (params: { lat: number; lng: number; mode?: "pickup" | "dropoff" }) =>
      apiClient.get<CoverageCheckResult>("/zones/check-coverage", params),
    onError: (err) => {
      toast.error("Coverage check failed", extractApiErrorMessage(err));
    },
  });
}

export function useValidateTripGeography() {
  return useMutation({
    mutationFn: (payload: {
      pickup_latitude: number;
      pickup_longitude: number;
      dropoff_latitude: number;
      dropoff_longitude: number;
    }) =>
      apiClient.post<TripGeographyValidation>("/zones/validate-trip", payload),
    onError: (err) => {
      toast.error("Trip validation failed", extractApiErrorMessage(err));
    },
  });
}

export function useUpdateZoneFarePolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      zoneId,
      payload,
    }: {
      zoneId: string;
      payload: FarePolicyPayload;
    }) =>
      apiClient.put<FareConfiguration>(`/zones/${zoneId}/fare-policy`, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "zones"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "city"] });
      toast.success("Zone fare override saved");
    },
    onError: (err) => {
      toast.error(
        "Failed to save zone fare override",
        extractApiErrorMessage(err)
      );
    },
  });
}
