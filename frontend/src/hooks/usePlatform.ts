"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  AdminActivityLogItem,
  AdminPassengerItem,
  AdminReportOverview,
  CaptainDueItem,
  CashCollectionItem,
  CommissionConfiguration,
  DispatchQRConfig,
  FareConfiguration,
  FinancialLedgerEntry,
  FinancialSummary,
  NotificationItem,
  PaginatedResponse,
  PromotionItem,
  SettlementItem,
  SupportTicket,
  SupportTicketDetail,
  WeeklyDispatchItem,
} from "@/types";
import { toast } from "@/components/ui/Toast";

// ============================================================================
// Notifications (Passenger, Captain, Admin)
// ============================================================================

export function useNotifications(skip = 0, limit = 20) {
  return useQuery({
    queryKey: ["notifications", "list", skip, limit],
    queryFn: () =>
      apiClient.get<NotificationItem[]>("/notifications", { skip, limit }),
    enabled: Boolean(apiClient.getAccessToken()),
    retry: 1,
  });
}

export function useUnreadNotificationCount() {
  return useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: () =>
      apiClient.get<{ unread_count: number }>("/notifications/unread-count"),
    enabled: Boolean(apiClient.getAccessToken()),
    refetchInterval: 30000,
    retry: 1,
  });
}

export function useMarkNotificationRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => apiClient.put(`/notifications/${id}/read`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => apiClient.put("/notifications/read-all"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      toast.success("All notifications marked as read");
    },
    onError: (err) => {
      toast.error("Failed to mark read", extractApiErrorMessage(err));
    },
  });
}

export function useBroadcastNotification() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      target: "all_passengers" | "all_captains" | "all_users";
      city_id?: string | null;
      subject: string;
      body: string;
    }) => apiClient.post("/notifications/broadcast", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      toast.success("Broadcast sent");
    },
    onError: (err) => {
      toast.error("Failed to broadcast", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Support Tickets (Passenger, Captain, Admin)
// ============================================================================

export function useSupportTickets(statusFilter?: string) {
  return useQuery({
    queryKey: ["support", "tickets", statusFilter || "all"],
    queryFn: () =>
      apiClient.get<SupportTicket[]>("/support/tickets", {
        ...(statusFilter && statusFilter !== "all"
          ? { status_filter: statusFilter }
          : {}),
      }),
    retry: 1,
  });
}

export function useSupportTicketDetail(ticketId?: string | null) {
  return useQuery({
    queryKey: ["support", "ticket", ticketId],
    queryFn: () =>
      apiClient.get<SupportTicketDetail>(`/support/tickets/${ticketId}`),
    enabled: !!ticketId,
    retry: 1,
  });
}

export function useReplySupportTicket() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      ticketId,
      message,
      is_internal_note = false,
    }: {
      ticketId: string;
      message: string;
      is_internal_note?: boolean;
    }) =>
      apiClient.post(`/support/tickets/${ticketId}/messages`, {
        message,
        is_internal_note,
      }),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["support", "ticket", vars.ticketId],
      });
      queryClient.invalidateQueries({ queryKey: ["support", "tickets"] });
      toast.success("Reply sent");
    },
    onError: (err) => {
      toast.error("Failed to send reply", extractApiErrorMessage(err));
    },
  });
}

export function useUpdateSupportTicket() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      ticketId,
      payload,
    }: {
      ticketId: string;
      payload: { status?: string; priority?: string };
    }) => apiClient.put(`/support/tickets/${ticketId}`, payload),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({
        queryKey: ["support", "ticket", vars.ticketId],
      });
      queryClient.invalidateQueries({ queryKey: ["support", "tickets"] });
      toast.success("Ticket updated");
    },
    onError: (err) => {
      toast.error("Failed to update ticket", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Admin Live Rides Emergency Cancel
// ============================================================================

export function useAdminCancelRide() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      rideOrRequestId,
      reason,
    }: {
      rideOrRequestId: string;
      reason?: string;
    }) =>
      apiClient.post(`/admin/rides/${rideOrRequestId}/cancel`, {
        ...(reason ? { reason } : {}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "rides"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
      toast.warning("Ride cancelled by Admin");
    },
    onError: (err) => {
      toast.error("Failed to cancel ride", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Admin Passengers
// ============================================================================

export function useAdminPassengers(params?: {
  search?: string;
  blocked?: boolean;
  skip?: number;
  limit?: number;
}) {
  return useQuery({
    queryKey: ["admin", "passengers", params],
    queryFn: () =>
      apiClient.get<AdminPassengerItem[]>("/admin/passengers", params),
    retry: 1,
  });
}

export function useBlockPassenger() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      passengerId,
      reason,
    }: {
      passengerId: string;
      reason: string;
    }) =>
      apiClient.post(`/admin/passengers/${passengerId}/block`, { reason }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "passengers"] });
      toast.warning("Passenger blocked");
    },
    onError: (err) => {
      toast.error("Failed to block passenger", extractApiErrorMessage(err));
    },
  });
}

export function useUnblockPassenger() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (passengerId: string) =>
      apiClient.post(`/admin/passengers/${passengerId}/unblock`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "passengers"] });
      toast.success("Passenger unblocked");
    },
    onError: (err) => {
      toast.error("Failed to unblock passenger", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Fare & Commission Configurations (M7)
// ============================================================================

export function useFareConfigurations(vehicleCategorySlug?: string) {
  return useQuery({
    queryKey: ["admin", "fare-configurations", vehicleCategorySlug || "all"],
    queryFn: () =>
      apiClient.get<FareConfiguration[]>("/fare/configurations", {
        ...(vehicleCategorySlug && vehicleCategorySlug !== "all"
          ? { vehicle_category_slug: vehicleCategorySlug }
          : {}),
      }),
    retry: 1,
  });
}

export function useCreateFareConfiguration() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      city_id?: string | null;
      zone_id?: string | null;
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
      effective_from: string;
      effective_until?: string | null;
    }) => apiClient.post<FareConfiguration>("/fare/configurations", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "fare-configurations"],
      });
      queryClient.invalidateQueries({
        queryKey: ["vehicle-categories"],
      });
      toast.success("Fare configuration created");
    },
    onError: (err) => {
      toast.error(
        "Failed to create fare configuration",
        extractApiErrorMessage(err)
      );
    },
  });
}

export function useUpdateFareConfiguration() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      configId,
      payload,
    }: {
      configId: string;
      payload: Partial<FareConfiguration>;
    }) =>
      apiClient.put<FareConfiguration>(
        `/fare/configurations/${configId}`,
        payload
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["admin", "fare-configurations"],
      });
      queryClient.invalidateQueries({
        queryKey: ["vehicle-categories"],
      });
      toast.success("Fare configuration updated");
    },
    onError: (err) => {
      toast.error(
        "Failed to update fare configuration",
        extractApiErrorMessage(err)
      );
    },
  });
}

export function useCommissionConfigurations() {
  return useQuery({
    queryKey: ["admin", "commissions"],
    queryFn: () =>
      apiClient.get<CommissionConfiguration[]>("/financial/commissions"),
    retry: 1,
  });
}

export function useCreateCommissionConfiguration() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      city_id?: string | null;
      commission_rate_percent: number;
      minimum_commission_paise: number;
      effective_from: string;
      effective_until?: string | null;
    }) => apiClient.post<CommissionConfiguration>("/financial/commissions", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "commissions"] });
      toast.success("Commission rule created");
    },
    onError: (err) => {
      toast.error("Failed to create commission rule", extractApiErrorMessage(err));
    },
  });
}

export function useUpdateCommissionConfiguration() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      configId,
      payload,
    }: {
      configId: string;
      payload: {
        commission_rate_percent?: number;
        minimum_commission_paise?: number;
        is_active?: boolean;
        effective_until?: string | null;
      };
    }) =>
      apiClient.put<CommissionConfiguration>(
        `/financial/commissions/${configId}`,
        payload
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "commissions"] });
      toast.success("Commission rule updated");
    },
    onError: (err) => {
      toast.error("Failed to update commission rule", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Financial Ledger, Cash Collections & Settlements (M7)
// ============================================================================

export function useFinancialSummary(cityId?: string) {
  return useQuery({
    queryKey: ["admin", "financial", "summary", cityId || "all"],
    queryFn: () =>
      apiClient.get<FinancialSummary>("/financial/summary", {
        ...(cityId ? { city_id: cityId } : {}),
      }),
    retry: 1,
  });
}

export function useFinancialLedgerEntries(params: {
  page?: number;
  size?: number;
  entity_type?: string;
  transaction_type?: string;
}) {
  return useQuery({
    queryKey: ["admin", "financial", "ledger", params],
    queryFn: () =>
      apiClient.get<PaginatedResponse<FinancialLedgerEntry>>(
        "/financial/ledger/entries",
        params
      ),
    retry: 1,
  });
}

export function useCashCollections(page = 1, size = 20) {
  return useQuery({
    queryKey: ["admin", "financial", "collections", page, size],
    queryFn: () =>
      apiClient.get<PaginatedResponse<CashCollectionItem>>(
        "/financial/cash-collections",
        { page, size }
      ),
    retry: 1,
  });
}

export function useCaptainDues() {
  return useQuery({
    queryKey: ["admin", "financial", "captain-dues"],
    queryFn: () => apiClient.get<CaptainDueItem[]>("/financial/captain-dues"),
    retry: 1,
  });
}

export function useSettlements(page = 1, size = 20, statusFilter?: string) {
  return useQuery({
    queryKey: ["admin", "financial", "settlements", page, size, statusFilter],
    queryFn: () =>
      apiClient.get<PaginatedResponse<SettlementItem>>(
        "/financial/settlements",
        {
          page,
          size,
          ...(statusFilter && statusFilter !== "all"
            ? { status_filter: statusFilter }
            : {}),
        }
      ),
    retry: 1,
  });
}

export function useGenerateSettlement() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      captain_id: string;
      adjustments_paise?: number;
      notes?: string;
    }) => apiClient.post("/financial/settlements/generate", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "financial"] });
      toast.success("Settlement generated");
    },
    onError: (err) => {
      toast.error("Failed to generate settlement", extractApiErrorMessage(err));
    },
  });
}

export function useMarkSettlementPaid() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      settlementId,
      payment_method,
      reference_number,
    }: {
      settlementId: string;
      payment_method?: "bank_transfer" | "cash" | "adjustment";
      reference_number?: string;
    }) =>
      apiClient.post(`/financial/settlements/${settlementId}/mark-paid`, {
        payment_method: payment_method || "bank_transfer",
        ...(reference_number ? { reference_number } : {}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "financial"] });
      toast.success("Settlement marked as paid");
    },
    onError: (err) => {
      toast.error("Failed to mark settlement paid", extractApiErrorMessage(err));
    },
  });
}

// ============================================================================
// Promotions, Reporting & Activity Logs (M8)
// ============================================================================

export function useAdminPromotions() {
  return useQuery({
    queryKey: ["admin", "promotions"],
    queryFn: () => apiClient.get<PromotionItem[]>("/admin/promotions"),
    retry: 1,
  });
}

export function useCreatePromotion() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      code: string;
      description?: string | null;
      discount_type: "fixed" | "percentage";
      discount_value_paise?: number | null;
      discount_percent?: number | null;
      minimum_fare_paise: number;
      maximum_discount_paise?: number | null;
      start_at: string;
      end_at: string;
      usage_limit?: number | null;
      city_id?: string | null;
      is_active?: boolean;
    }) => apiClient.post<PromotionItem>("/admin/promotions", payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "promotions"] });
      toast.success("Promotion created");
    },
    onError: (err) => {
      toast.error("Failed to create promotion", extractApiErrorMessage(err));
    },
  });
}

export function useUpdatePromotion() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      promoId,
      payload,
    }: {
      promoId: string;
      payload: Partial<PromotionItem>;
    }) => apiClient.put<PromotionItem>(`/admin/promotions/${promoId}`, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "promotions"] });
      toast.success("Promotion updated");
    },
    onError: (err) => {
      toast.error("Failed to update promotion", extractApiErrorMessage(err));
    },
  });
}

export function useAdminReportsOverview(cityId?: string) {
  return useQuery({
    queryKey: ["admin", "reports", "overview", cityId || "all"],
    queryFn: () =>
      apiClient.get<AdminReportOverview>("/admin/reports/overview", {
        ...(cityId ? { city_id: cityId } : {}),
      }),
    retry: 1,
  });
}

export function useAdminActivityLogs(limit = 50) {
  return useQuery({
    queryKey: ["admin", "activity-logs", limit],
    queryFn: () =>
      apiClient.get<AdminActivityLogItem[]>("/admin/activity-logs", { limit }),
    retry: 1,
  });
}

// ============================================================================
// Admin QR Config & Weekly Captain Commission Dispatch Verification
// ============================================================================

export function useAdminDispatchQR() {
  return useQuery({
    queryKey: ["admin", "financial", "dispatch-qr"],
    queryFn: () => apiClient.get<DispatchQRConfig>("/financial/dispatch-qr"),
    retry: 1,
  });
}

export function useUpdateAdminDispatchQR() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: {
      upiId?: string;
      payeeName?: string;
      paymentNote?: string;
      clearQrImage?: boolean;
      qrFile?: File | null;
    }) => {
      const formData = new FormData();
      if (payload.upiId !== undefined) formData.append("upi_id", payload.upiId);
      if (payload.payeeName !== undefined)
        formData.append("payee_name", payload.payeeName);
      if (payload.paymentNote !== undefined)
        formData.append("payment_note", payload.paymentNote);
      formData.append("clear_qr_image", String(Boolean(payload.clearQrImage)));
      if (payload.qrFile) formData.append("qr_file", payload.qrFile);
      return apiClient.putForm<DispatchQRConfig>("/financial/dispatch-qr", formData);
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["admin", "financial", "dispatch-qr"], updated);
      queryClient.invalidateQueries({ queryKey: ["admin", "financial"] });
      toast.success("Commission Payment QR saved");
    },
    onError: (err) => {
      toast.error("Failed to save QR settings", extractApiErrorMessage(err));
    },
  });
}

export function useWeeklyDispatches(
  page = 1,
  size = 20,
  statusFilter = "all"
) {
  return useQuery({
    queryKey: ["admin", "financial", "weekly-dispatches", page, size, statusFilter],
    queryFn: () =>
      apiClient.get<PaginatedResponse<WeeklyDispatchItem>>(
        "/financial/weekly-dispatches",
        {
          page,
          size,
          ...(statusFilter !== "all" ? { status_filter: statusFilter } : {}),
        }
      ),
    retry: 1,
  });
}

export function useApproveWeeklyDispatch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      dispatchId,
      adminNote,
    }: {
      dispatchId: string;
      adminNote?: string;
    }) =>
      apiClient.post<WeeklyDispatchItem>(
        `/financial/weekly-dispatches/${dispatchId}/approve`,
        adminNote ? { admin_note: adminNote } : {}
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "financial"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
      toast.success("Weekly dispatch approved & settled");
    },
    onError: (err) => {
      toast.error("Approval failed", extractApiErrorMessage(err));
    },
  });
}

export function useRejectWeeklyDispatch() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      dispatchId,
      rejectionReason,
    }: {
      dispatchId: string;
      rejectionReason: string;
    }) =>
      apiClient.post<WeeklyDispatchItem>(
        `/financial/weekly-dispatches/${dispatchId}/reject`,
        { rejection_reason: rejectionReason }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "financial"] });
      toast.info("Weekly dispatch rejected — captain notified");
    },
    onError: (err) => {
      toast.error("Rejection failed", extractApiErrorMessage(err));
    },
  });
}
