"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, getApiBaseUrl } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { toast } from "@/components/ui/Toast";
import { prepareDocumentUploadFile } from "@/lib/image-upload";
import {
  PaginatedRentalVehicles,
  ProviderApplicationDetail,
  ProviderDocument,
  ProviderProfile,
  RentalAvailabilityCalendar,
  RentalBooking,
  RentalCityOption,
  RentalDispute,
  RentalMarketplaceSettings,
  RentalPaymentRecord,
  RentalQuoteBreakdown,
  RentalVehicle,
  RentalVehicleImage,
} from "@/types/rental";
import { AuthTokens } from "@/types/auth";

export function resolveRentalMediaUrl(path?: string | null): string | null {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  const base = getApiBaseUrl();
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

// ─── Public Discovery, Quotes & Customer Rental Hooks ─────────────────────────

export function useRentalSettings() {
  return useQuery({
    queryKey: ["rentals", "settings"],
    queryFn: () => apiClient.get<RentalMarketplaceSettings>("/rentals/settings"),
    staleTime: 60 * 1000,
    retry: 1,
  });
}

export function useRentalCities() {
  return useQuery({
    queryKey: ["rentals", "cities"],
    queryFn: () => apiClient.get<RentalCityOption[]>("/rentals/cities"),
    staleTime: 60 * 1000,
    retry: 1,
  });
}

export function usePublicRentalProviders(cityId?: string) {
  return useQuery({
    queryKey: ["rentals", "providers-public", cityId || "all"],
    queryFn: () =>
      apiClient.get<
        Array<{
          id: string;
          business_name: string;
          slug: string;
          business_type: string;
          is_verified: boolean;
        }>
      >("/rentals/providers", cityId ? { city_id: cityId } : undefined),
    staleTime: 60 * 1000,
  });
}

export interface RentalSearchParams {
  city_id?: string;
  start_at?: string;
  end_at?: string;
  category?: string;
  min_budget_paise?: number;
  max_budget_paise?: number;
  min_seats?: number;
  transmission?: string;
  fuel_type?: string;
  has_ac?: boolean;
  rental_mode?: "self_drive" | "with_driver" | "";
  driver_available?: boolean;
  provider_id?: string;
  available_only?: boolean;
  q?: string;
  sort_by?: "recommended" | "price_asc" | "price_desc" | "seats_desc";
  page?: number;
  page_size?: number;
}

export function useSearchRentalCars(params: RentalSearchParams) {
  const cleanParams: Record<string, unknown> = {};
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      cleanParams[k] = v;
    }
  });
  return useQuery({
    queryKey: ["rentals", "cars", cleanParams],
    queryFn: () => apiClient.get<PaginatedRentalVehicles>("/rentals/cars", cleanParams),
    placeholderData: (prev) => prev,
  });
}

export function usePublicRentalCar(vehicleId: string, startAt?: string, endAt?: string) {
  return useQuery({
    queryKey: ["rentals", "car", vehicleId, startAt || "", endAt || ""],
    queryFn: () =>
      apiClient.get<RentalVehicle>(`/rentals/cars/${vehicleId}`, {
        ...(startAt && endAt ? { start_at: startAt, end_at: endAt } : {}),
      }),
    enabled: Boolean(vehicleId),
  });
}

export function usePublicCarBookedWindows(vehicleId: string) {
  return useQuery({
    queryKey: ["rentals", "car", vehicleId, "booked-windows"],
    queryFn: () =>
      apiClient.get<Array<{ start_at: string; end_at: string; type: string }>>(
        `/rentals/cars/${vehicleId}/booked-windows`
      ),
    enabled: Boolean(vehicleId),
  });
}

export function useQuoteRentalCar(vehicleId: string) {
  return useMutation({
    mutationFn: (payload: { start_at: string; end_at: string; with_driver: boolean }) =>
      apiClient.post<RentalQuoteBreakdown>(`/rentals/cars/${vehicleId}/quote`, payload),
    onError: (err) => {
      toast.error("Unable to calculate quote", extractApiErrorMessage(err));
    },
  });
}

export function useCreateRentalBooking() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      vehicle_id: string;
      start_at: string;
      end_at: string;
      with_driver: boolean;
      pickup_type: "provider_hub" | "delivery";
      pickup_address?: string;
      dropoff_address?: string;
      customer_name?: string;
      customer_phone?: string;
      customer_email?: string;
      special_requests?: string;
      payment_method: "pay_at_pickup_cash" | "provider_direct_upi";
      idempotency_key: string;
    }) => apiClient.post<RentalBooking>("/rentals/bookings", payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["rentals", "my-bookings"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cars"] });
      toast.success("Booking Request Sent", `Reference ${created.booking_code}`);
    },
    onError: (err) => {
      toast.error("Booking request failed", extractApiErrorMessage(err));
    },
  });
}

export function useMyRentalBookings(enabled = true) {
  return useQuery({
    queryKey: ["rentals", "my-bookings"],
    queryFn: () => apiClient.get<RentalBooking[]>("/rentals/bookings/me"),
    enabled,
  });
}

export function useCancelMyRentalBooking() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ bookingId, reason }: { bookingId: string; reason: string }) =>
      apiClient.post<RentalBooking>(`/rentals/bookings/me/${bookingId}/cancel`, { reason }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["rentals", "my-bookings"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cars"] });
      toast.success("Rental booking cancelled");
    },
    onError: (err) => {
      toast.error("Cancellation failed", extractApiErrorMessage(err));
    },
  });
}

export function useRaiseRentalDispute() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      bookingId,
      category,
      subject,
      description,
    }: {
      bookingId: string;
      category: string;
      subject: string;
      description: string;
    }) =>
      apiClient.post<RentalDispute>(`/rentals/bookings/me/${bookingId}/disputes`, {
        booking_id: bookingId,
        category,
        subject,
        description,
      }),
    onSuccess: (d) => {
      queryClient.invalidateQueries({ queryKey: ["rentals", "my-disputes"] });
      toast.success("Dispute submitted", `Ticket ${d.dispute_code}`);
    },
    onError: (err) => {
      toast.error("Failed to submit dispute", extractApiErrorMessage(err));
    },
  });
}

export function useMyRentalDisputes(enabled = true) {
  return useQuery({
    queryKey: ["rentals", "my-disputes"],
    queryFn: () => apiClient.get<RentalDispute[]>("/rentals/bookings/me/disputes"),
    enabled,
  });
}

// ─── Partner Application & Activation Hooks ───────────────────────────────────

export function useApplyProvider() {
  return useMutation({
    mutationFn: (payload: {
      business_name: string;
      business_type: "individual" | "agency" | "fleet_operator";
      owner_name: string;
      mobile_number: string;
      email: string;
      primary_city_id: string;
      business_address: string;
      service_areas: string[];
      operating_city_ids: string[];
      years_in_operation?: number;
      fleet_size_estimate?: number;
      gst_number?: string;
      pan_number?: string;
      operational_notes?: string;
    }) =>
      apiClient.post<{
        id: string;
        application_code: string;
        status: string;
        upload_token: string;
        message: string;
        created_at: string;
      }>("/rentals/providers/apply", payload),
    onError: (err) => {
      toast.error("Application submission failed", extractApiErrorMessage(err));
    },
  });
}

export function useUploadApplicationDocument() {
  return useMutation({
    mutationFn: async ({
      applicationId,
      uploadToken,
      documentType,
      file,
    }: {
      applicationId: string;
      uploadToken: string;
      documentType: string;
      file: File;
    }) => {
      const prepared = await prepareDocumentUploadFile(file);
      const fd = new FormData();
      fd.append("document_type", documentType);
      fd.append("upload_token", uploadToken);
      fd.append("file", prepared);
      return apiClient.postForm<ProviderDocument>(
        `/rentals/providers/applications/${applicationId}/documents`,
        fd
      );
    },
    onError: (err) => {
      toast.error("Document upload failed", extractApiErrorMessage(err));
    },
  });
}

export function useVerifyActivationToken(token: string) {
  return useQuery({
    queryKey: ["rentals", "activate-verify", token],
    queryFn: () =>
      apiClient.get<{
        valid: boolean;
        business_name: string;
        owner_name: string;
        masked_email: string;
        masked_mobile: string;
        expires_at: string;
      }>("/rentals/providers/activate/verify", { token }),
    enabled: Boolean(token && token.length >= 16),
    retry: false,
  });
}

export function useCompleteProviderActivation() {
  return useMutation({
    mutationFn: (payload: {
      token: string;
      password: string;
      confirm_email: string;
      confirm_mobile: string;
      accept_terms: boolean;
    }) => apiClient.post<AuthTokens>("/rentals/providers/activate", payload),
    onError: (err) => {
      toast.error("Activation failed", extractApiErrorMessage(err));
    },
  });
}

// ─── Provider Tenant Portal Hooks ─────────────────────────────────────────────

export function useProviderDashboard() {
  return useQuery({
    queryKey: ["provider", "dashboard"],
    queryFn: () =>
      apiClient.get<{
        provider: ProviderProfile;
        metrics: {
          total_vehicles: number;
          published_vehicles: number;
          draft_vehicles: number;
          paused_vehicles: number;
          pending_bookings: number;
          confirmed_bookings: number;
          active_rentals: number;
          completed_bookings: number;
          cancelled_bookings: number;
          upcoming_bookings: number;
          driver_conflict_count: number;
          gross_rental_revenue_paise: number;
          provider_net_revenue_paise: number;
        };
        recent_bookings: RentalBooking[];
      }>("/provider/dashboard"),
  });
}

export function useProviderProfile() {
  return useQuery({
    queryKey: ["provider", "profile"],
    queryFn: () => apiClient.get<ProviderProfile>("/provider/profile"),
  });
}

export function useUpdateProviderProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiClient.put<ProviderProfile>("/provider/profile", payload),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["provider", "profile"] });
      queryClient.invalidateQueries({ queryKey: ["provider", "dashboard"] });
      if (updated.requires_reverification) {
        toast.info(
          "Profile updated",
          "Verified identity changes were flagged for admin re-verification."
        );
      } else {
        toast.success("Business profile saved");
      }
    },
    onError: (err) => {
      toast.error("Failed to update profile", extractApiErrorMessage(err));
    },
  });
}

export function useUploadProviderLogo() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const prepared = await prepareDocumentUploadFile(file);
      const fd = new FormData();
      fd.append("file", prepared);
      return apiClient.postForm<ProviderProfile>("/provider/profile/logo", fd);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "profile"] });
      toast.success("Logo updated");
    },
    onError: (err) => {
      toast.error("Logo upload failed", extractApiErrorMessage(err));
    },
  });
}

export function useProviderVehicles() {
  return useQuery({
    queryKey: ["provider", "vehicles"],
    queryFn: () => apiClient.get<RentalVehicle[]>("/provider/vehicles"),
  });
}

export function useProviderVehicleDetail(vehicleId: string) {
  return useQuery({
    queryKey: ["provider", "vehicle", vehicleId],
    queryFn: () => apiClient.get<RentalVehicle>(`/provider/vehicles/${vehicleId}`),
    enabled: Boolean(vehicleId),
  });
}

export function useCreateProviderVehicle() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiClient.post<RentalVehicle>("/provider/vehicles", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
      queryClient.invalidateQueries({ queryKey: ["provider", "dashboard"] });
      toast.success("Vehicle added to your fleet");
    },
    onError: (err) => {
      toast.error("Could not create vehicle", extractApiErrorMessage(err));
    },
  });
}

export function useUpdateProviderVehicle(vehicleId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiClient.put<RentalVehicle>(`/provider/vehicles/${vehicleId}`, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId] });
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
      queryClient.invalidateQueries({ queryKey: ["rentals", "cars"] });
      toast.success("Vehicle updated");
    },
    onError: (err) => {
      toast.error("Update failed", extractApiErrorMessage(err));
    },
  });
}

export function useToggleProviderVehicleStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      vehicleId,
      status,
      is_available_toggle,
    }: {
      vehicleId: string;
      status?: "draft" | "published" | "paused";
      is_available_toggle?: boolean;
    }) =>
      apiClient.patch<RentalVehicle>(`/provider/vehicles/${vehicleId}/status`, {
        ...(status !== undefined ? { status } : {}),
        ...(is_available_toggle !== undefined ? { is_available_toggle } : {}),
      }),
    onSuccess: (_, vars) => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vars.vehicleId] });
      queryClient.invalidateQueries({ queryKey: ["provider", "dashboard"] });
      toast.success("Vehicle availability updated");
    },
    onError: (err) => {
      toast.error("Status change failed", extractApiErrorMessage(err));
    },
  });
}

export function useDeleteProviderVehicle() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vehicleId: string) =>
      apiClient.delete<{ outcome: string }>(`/provider/vehicles/${vehicleId}`),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
      queryClient.invalidateQueries({ queryKey: ["provider", "dashboard"] });
      toast.success(res.outcome === "archived" ? "Vehicle archived" : "Vehicle deleted");
    },
    onError: (err) => {
      toast.error("Delete failed", extractApiErrorMessage(err));
    },
  });
}

export function useUploadVehicleImage(vehicleId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      file,
      imageCategory,
      isCover,
    }: {
      file: File;
      imageCategory: string;
      isCover?: boolean;
    }) => {
      const prepared = await prepareDocumentUploadFile(file);
      const fd = new FormData();
      fd.append("image_category", imageCategory);
      fd.append("is_cover", String(Boolean(isCover)));
      fd.append("file", prepared);
      return apiClient.postForm<RentalVehicleImage>(
        `/provider/vehicles/${vehicleId}/images`,
        fd
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId] });
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
    },
    onError: (err) => {
      toast.error("Image upload failed", extractApiErrorMessage(err));
    },
  });
}

export function useManageVehicleImages(vehicleId: string) {
  const queryClient = useQueryClient();

  const reorder = useMutation({
    mutationFn: (imageIds: string[]) =>
      apiClient.put<RentalVehicleImage[]>(
        `/provider/vehicles/${vehicleId}/images/reorder`,
        { image_ids: imageIds }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId] });
    },
  });

  const setCover = useMutation({
    mutationFn: ({ imageId, imageCategory }: { imageId: string; imageCategory?: string }) =>
      apiClient.patch<RentalVehicleImage>(
        `/provider/vehicles/${vehicleId}/images/${imageId}`,
        { is_cover: true, ...(imageCategory ? { image_category: imageCategory } : {}) }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId] });
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
      toast.success("Cover image updated");
    },
  });

  const replace = useMutation({
    mutationFn: async ({ imageId, file }: { imageId: string; file: File }) => {
      const prepared = await prepareDocumentUploadFile(file);
      const fd = new FormData();
      fd.append("file", prepared);
      return apiClient.postForm<RentalVehicleImage>(
        `/provider/vehicles/${vehicleId}/images/${imageId}/replace`,
        fd
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId] });
      toast.success("Image replaced");
    },
    onError: (err) => {
      toast.error("Replace failed", extractApiErrorMessage(err));
    },
  });

  const remove = useMutation({
    mutationFn: (imageId: string) =>
      apiClient.delete(`/provider/vehicles/${vehicleId}/images/${imageId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId] });
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicles"] });
      toast.success("Image removed");
    },
  });

  return { reorder, setCover, replace, remove };
}

export function useVehicleCalendar(vehicleId: string) {
  return useQuery({
    queryKey: ["provider", "vehicle", vehicleId, "calendar"],
    queryFn: () =>
      apiClient.get<RentalAvailabilityCalendar>(`/provider/vehicles/${vehicleId}/calendar`),
    enabled: Boolean(vehicleId),
  });
}

export function useAddAvailabilityBlock(vehicleId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      start_at: string;
      end_at: string;
      block_type: "manual_block" | "maintenance";
      reason?: string;
    }) => apiClient.post(`/provider/vehicles/${vehicleId}/blocks`, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId, "calendar"] });
      toast.success("Dates blocked cleanly");
    },
    onError: (err) => {
      toast.error("Cannot block dates", extractApiErrorMessage(err));
    },
  });
}

export function useDeleteAvailabilityBlock(vehicleId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (blockId: string) =>
      apiClient.delete(`/provider/vehicles/${vehicleId}/blocks/${blockId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider", "vehicle", vehicleId, "calendar"] });
      toast.success("Blocked dates released");
    },
  });
}

export function useProviderBookings(statusFilter?: string) {
  return useQuery({
    queryKey: ["provider", "bookings", statusFilter || "all"],
    queryFn: () =>
      apiClient.get<RentalBooking[]>(
        "/provider/bookings",
        statusFilter ? { status_filter: statusFilter } : undefined
      ),
  });
}

export function useProviderBookingActions() {
  const queryClient = useQueryClient();
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["provider", "bookings"] });
    queryClient.invalidateQueries({ queryKey: ["provider", "dashboard"] });
  };

  const confirm = useMutation({
    mutationFn: ({ bookingId, reason }: { bookingId: string; reason?: string }) =>
      apiClient.post<RentalBooking>(`/provider/bookings/${bookingId}/confirm`, { reason }),
    onSuccess: () => {
      invalidate();
      toast.success("Booking confirmed");
    },
    onError: (err) => toast.error("Could not confirm booking", extractApiErrorMessage(err)),
  });

  const reject = useMutation({
    mutationFn: ({ bookingId, reason }: { bookingId: string; reason: string }) =>
      apiClient.post<RentalBooking>(`/provider/bookings/${bookingId}/reject`, { reason }),
    onSuccess: () => {
      invalidate();
      toast.info("Booking request declined");
    },
    onError: (err) => toast.error("Reject failed", extractApiErrorMessage(err)),
  });

  const transition = useMutation({
    mutationFn: ({
      bookingId,
      targetStatus,
      reason,
    }: {
      bookingId: string;
      targetStatus: string;
      reason?: string;
    }) =>
      apiClient.post<RentalBooking>(
        `/provider/bookings/${bookingId}/status?target_status=${encodeURIComponent(targetStatus)}`,
        reason ? { reason } : {}
      ),
    onSuccess: () => {
      invalidate();
      toast.success("Booking status updated");
    },
    onError: (err) => toast.error("Status update failed", extractApiErrorMessage(err)),
  });

  const recordPayment = useMutation({
    mutationFn: ({
      bookingId,
      ...payload
    }: {
      bookingId: string;
      record_type: "rental_charge" | "security_deposit" | "deposit_refund" | "rental_refund";
      payment_method: "cash" | "provider_direct_upi" | "bank_transfer";
      amount_paise: number;
      status: "pending" | "verified_paid" | "refunded" | "failed";
      external_reference?: string;
      notes?: string;
    }) => apiClient.post<RentalPaymentRecord>(`/provider/bookings/${bookingId}/payments`, payload),
    onSuccess: () => {
      invalidate();
      toast.success("Payment record saved");
    },
    onError: (err) => toast.error("Payment update failed", extractApiErrorMessage(err)),
  });

  return { confirm, reject, transition, recordPayment };
}

// ─── Super Admin Rent a Car Governance Hooks ──────────────────────────────────

export function useAdminRentalAnalytics() {
  return useQuery({
    queryKey: ["admin", "rentals", "analytics"],
    queryFn: () =>
      apiClient.get<{
        applications: Record<string, number>;
        providers: Record<string, number>;
        vehicles: Record<string, number>;
        bookings: Record<string, number>;
        financial: { gross_rental_volume_paise: number; platform_commission_paise: number };
        open_disputes: number;
      }>("/admin/rentals/analytics"),
  });
}

export function useAdminRentalApplications(statusFilter?: string, q?: string) {
  return useQuery({
    queryKey: ["admin", "rentals", "applications", statusFilter || "all", q || ""],
    queryFn: () =>
      apiClient.get<ProviderApplicationDetail[]>("/admin/rentals/applications", {
        ...(statusFilter ? { status_filter: statusFilter } : {}),
        ...(q ? { q } : {}),
      }),
  });
}

export function useAdminReviewApplication() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      applicationId,
      action,
      notes,
      reason,
    }: {
      applicationId: string;
      action: "under_review" | "request_info" | "approve" | "reject" | "suspend";
      notes?: string;
      reason?: string;
    }) =>
      apiClient.post<{
        application: ProviderApplicationDetail;
        provider_id?: string | null;
        invitation?: {
          activation_link: string;
          expires_at: string;
          email_delivered: boolean;
          email_detail: string;
        } | null;
      }>(`/admin/rentals/applications/${applicationId}/review`, {
        action,
        notes,
        reason,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success("Application updated");
    },
    onError: (err) => toast.error("Action failed", extractApiErrorMessage(err)),
  });
}

export function useAdminRentalProviders(statusFilter?: string) {
  return useQuery({
    queryKey: ["admin", "rentals", "providers", statusFilter || "all"],
    queryFn: () =>
      apiClient.get<ProviderProfile[]>(
        "/admin/rentals/providers",
        statusFilter ? { status_filter: statusFilter } : undefined
      ),
  });
}

export function useAdminRentalVehicles(providerId?: string, statusFilter?: string) {
  return useQuery({
    queryKey: ["admin", "rentals", "vehicles", providerId || "all", statusFilter || "all"],
    queryFn: () =>
      apiClient.get<RentalVehicle[]>("/admin/rentals/vehicles", {
        ...(providerId ? { provider_id: providerId } : {}),
        ...(statusFilter ? { status_filter: statusFilter } : {}),
      }),
  });
}

export function useAdminRentalBookings(statusFilter?: string) {
  return useQuery({
    queryKey: ["admin", "rentals", "bookings", statusFilter || "all"],
    queryFn: () =>
      apiClient.get<RentalBooking[]>(
        "/admin/rentals/bookings",
        statusFilter ? { status_filter: statusFilter } : undefined
      ),
  });
}

export function useAdminRentalDisputes(statusFilter?: string) {
  return useQuery({
    queryKey: ["admin", "rentals", "disputes", statusFilter || "all"],
    queryFn: () =>
      apiClient.get<RentalDispute[]>(
        "/admin/rentals/disputes",
        statusFilter ? { status_filter: statusFilter } : undefined
      ),
  });
}

export function useAdminRentalSettings() {
  return useQuery({
    queryKey: ["admin", "rentals", "settings"],
    queryFn: () => apiClient.get<RentalMarketplaceSettings>("/admin/rentals/settings"),
  });
}
