"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useAuthStore } from "@/store/authStore";
import {
  AutocompletePrediction,
  City,
  EmergencyContact,
  MapsClientConfig,
  NearbyCaptain,
  PassengerProfile,
  RecentSearch,
  RouteCalculationResult,
  SavedLocation,
  SavedLocationType,
  ServiceZone,
  SOSAlertResponse,
  SupportTicket,
} from "@/types";
import { toast } from "@/components/ui/Toast";

// ============================================================================
// Passenger Profile & Account
// ============================================================================

export function usePassengerProfile() {
  return useQuery({
    queryKey: ["passenger", "profile"],
    queryFn: () => apiClient.get<PassengerProfile>("/passengers/me"),
    retry: 1,
  });
}

export interface UpdatePassengerProfilePayload {
  full_name?: string | null;
  email?: string | null;
  gender?: string | null;
  date_of_birth?: string | null;
}

export function useUpdatePassengerProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdatePassengerProfilePayload) =>
      apiClient.put<PassengerProfile>("/passengers/me", payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["passenger", "profile"], updated);
      toast.success("Profile updated", "Your details have been saved.");
    },
    onError: (err) => {
      toast.error("Failed to update profile", extractApiErrorMessage(err));
    },
  });
}

export function useDeletePassengerAccount() {
  const router = useRouter();
  const logout = useAuthStore((s) => s.logout);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      apiClient.delete<{ message?: string }>("/passengers/me/account"),
    onSuccess: () => {
      queryClient.clear();
      logout();
      toast.info("Account deleted", "Your Reisen passenger account has been deactivated.");
      router.replace("/");
    },
    onError: (err) => {
      toast.error("Failed to delete account", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Saved Locations
// ============================================================================

export function useSavedLocations() {
  return useQuery({
    queryKey: ["passenger", "saved-locations"],
    queryFn: () =>
      apiClient.get<SavedLocation[]>("/passengers/me/saved-locations"),
    retry: 1,
  });
}

export interface SaveLocationPayload {
  label: string;
  location_type: SavedLocationType;
  address: string;
  latitude: number;
  longitude: number;
  place_id?: string | null;
}

export function useSaveLocation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: SaveLocationPayload) =>
      apiClient.post<SavedLocation>("/passengers/me/saved-locations", payload),
    onSuccess: (loc) => {
      queryClient.invalidateQueries({
        queryKey: ["passenger", "saved-locations"],
      });
      toast.success(`Saved "${loc.label}"`);
    },
    onError: (err) => {
      toast.error("Could not save location", extractApiErrorMessage(err));
    },
  });
}

export function useDeleteSavedLocation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (locationId: string) =>
      apiClient.delete<{ message?: string }>(
        `/passengers/me/saved-locations/${locationId}`
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["passenger", "saved-locations"],
      });
      toast.info("Saved place removed");
    },
    onError: (err) => {
      toast.error("Failed to remove saved place", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Recent Searches
// ============================================================================

export function useRecentSearches() {
  return useQuery({
    queryKey: ["passenger", "recent-searches"],
    queryFn: () =>
      apiClient.get<RecentSearch[]>("/passengers/me/recent-searches"),
    retry: 1,
  });
}

export interface RecordRecentSearchPayload {
  query_text: string;
  formatted_address: string;
  latitude: number;
  longitude: number;
  place_id?: string | null;
}

export function useRecordRecentSearch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: RecordRecentSearchPayload) =>
      apiClient.post<RecentSearch>("/passengers/me/recent-searches", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["passenger", "recent-searches"],
      });
    },
  });
}

export function useClearRecentSearches() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      apiClient.delete<{ message?: string }>("/passengers/me/recent-searches"),
    onSuccess: () => {
      queryClient.setQueryData(["passenger", "recent-searches"], []);
      toast.info("Recent searches cleared");
    },
    onError: (err) => {
      toast.error("Failed to clear searches", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Emergency Contacts & SOS
// ============================================================================

export function useEmergencyContacts() {
  return useQuery({
    queryKey: ["passenger", "emergency-contacts"],
    queryFn: () =>
      apiClient.get<EmergencyContact[]>("/passengers/me/emergency-contacts"),
    retry: 1,
  });
}

export function useAddEmergencyContact() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: Omit<EmergencyContact, "id">) =>
      apiClient.post<EmergencyContact>(
        "/passengers/me/emergency-contacts",
        payload
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["passenger", "emergency-contacts"],
      });
      toast.success("Emergency contact added");
    },
    onError: (err) => {
      toast.error(
        "Failed to add emergency contact",
        extractApiErrorMessage(err)
      );
    },
  });
}

export function useDeleteEmergencyContact() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (contactId: string) =>
      apiClient.delete<{ message?: string }>(
        `/passengers/me/emergency-contacts/${contactId}`
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["passenger", "emergency-contacts"],
      });
      toast.info("Emergency contact removed");
    },
    onError: (err) => {
      toast.error(
        "Failed to remove emergency contact",
        extractApiErrorMessage(err)
      );
    },
  });
}

export interface TriggerSOSPayload {
  ride_request_id?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  notes?: string | null;
}

export function useTriggerSOS() {
  return useMutation({
    mutationFn: (payload: TriggerSOSPayload) =>
      apiClient.post<SOSAlertResponse>("/passengers/me/sos", payload),
    onError: (err) => {
      toast.error("Failed to record SOS incident", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Active Cities, Zones & Maps Autocomplete / Geocoding
// ============================================================================

export function useActiveCities() {
  return useQuery({
    queryKey: ["public", "cities"],
    queryFn: () => apiClient.get<City[]>("/cities"),
    staleTime: 30_000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
}

export function useActiveZones(cityId?: string | null) {
  return useQuery({
    queryKey: ["public", "zones", cityId || "all"],
    queryFn: () =>
      apiClient.get<ServiceZone[]>("/zones", {
        is_active: true,
        ...(cityId ? { city_id: cityId } : {}),
      }),
    staleTime: 30_000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
}

export function useMapsClientConfig() {
  return useQuery({
    queryKey: ["maps", "config"],
    queryFn: () => apiClient.get<MapsClientConfig>("/maps/config"),
    staleTime: 10 * 60 * 1000,
    retry: 1,
  });
}

export function usePlacesAutocomplete(
  query: string,
  bias?: {
    lat?: number;
    lng?: number;
    cityId?: string | null;
    cityName?: string | null;
    zoneId?: string | null;
    radiusKm?: number;
  }
) {
  const trimmed = query.trim();
  return useQuery({
    queryKey: [
      "maps",
      "autocomplete",
      trimmed,
      bias?.lat != null ? Number(bias.lat.toFixed(3)) : null,
      bias?.lng != null ? Number(bias.lng.toFixed(3)) : null,
      bias?.cityId ?? null,
      bias?.zoneId ?? null,
    ],
    queryFn: ({ signal }) =>
      apiClient.get<{
        provider: string;
        predictions: AutocompletePrediction[];
      }>(
        "/locations/search",
        {
          q: trimmed,
          ...(bias?.lat !== undefined && bias?.lng !== undefined
            ? { lat: bias.lat, lon: bias.lng }
            : {}),
          ...(bias?.cityId ? { city_id: bias.cityId } : {}),
          ...(bias?.cityName ? { city_name: bias.cityName } : {}),
          ...(bias?.zoneId ? { zone_id: bias.zoneId } : {}),
          ...(bias?.radiusKm ? { radius_km: bias.radiusKm } : {}),
        },
        { signal }
      ),
    enabled: trimmed.length >= 2,
    placeholderData: (prev) => prev,
    staleTime: 30 * 1000,
    retry: 0,
  });
}

export interface GeocodeResult {
  formatted_address: string;
  latitude: number;
  longitude: number;
  place_id?: string | null;
}

export function useGeocodeAddress() {
  return useMutation({
    mutationFn: (address: string) =>
      apiClient.get<GeocodeResult>("/maps/geocode", { address }),
    onError: (err) => {
      toast.error("Could not locate address", extractApiErrorMessage(err));
    },
  });
}

export function useReverseGeocode() {
  return useMutation({
    mutationFn: ({ lat, lng }: { lat: number; lng: number }) =>
      apiClient.get<GeocodeResult>("/locations/reverse", { lat, lon: lng }),
  });
}

export function useCalculateRoute() {
  return useMutation({
    mutationFn: ({
      pickup,
      destination,
    }: {
      pickup: { latitude: number; longitude: number };
      destination: { latitude: number; longitude: number };
    }) =>
      apiClient.post<RouteCalculationResult>("/routes/calculate", {
        pickup,
        destination,
      }),
  });
}

export function useNearbyCaptains(
  lat?: number | null,
  lng?: number | null,
  enabled = true,
  vehicleCategory?: string | null
) {
  return useQuery({
    queryKey: [
      "captains",
      "nearby",
      lat != null ? Number(lat.toFixed(3)) : null,
      lng != null ? Number(lng.toFixed(3)) : null,
      vehicleCategory || "all",
    ],
    queryFn: () =>
      apiClient.get<{ captains: NearbyCaptain[]; count: number }>(
        "/captains/nearby",
        {
          lat,
          lng,
          radius_km: 5,
          ...(vehicleCategory ? { vehicle_category: vehicleCategory } : {}),
        }
      ),
    enabled: Boolean(enabled && lat != null && lng != null),
    refetchInterval: enabled ? 12000 : false,
    staleTime: 8000,
    retry: 0,
  });
}

// ============================================================================
// Support Tickets
// ============================================================================

export interface CreateSupportTicketPayload {
  category:
    | "payment_dispute"
    | "lost_item"
    | "safety_concern"
    | "driver_behavior"
    | "app_issue"
    | "other";
  subject: string;
  message: string;
  ride_id?: string | null;
  priority?: "low" | "medium" | "high" | "urgent";
}

export function useCreateSupportTicket() {
  return useMutation({
    mutationFn: (payload: CreateSupportTicketPayload) =>
      apiClient.post<SupportTicket>("/support/tickets", payload),
    onSuccess: (tkt) => {
      toast.success(
        "Support ticket raised",
        `Reference ${tkt.ticket_number || tkt.id} has been logged.`
      );
    },
    onError: (err) => {
      toast.error("Could not raise ticket", extractApiErrorMessage(err));
    },
  });
}
