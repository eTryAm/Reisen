"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiClient, getWsBaseUrl } from "@/lib/api-client";
import { ActiveRideRequest, CaptainActiveRide } from "@/types";

export interface ReisenSocketEvent {
  type: string;
  user_id?: string;
  user_type?: string;
  request_id?: string;
  ride_id?: string | null;
  city_id?: string;
  captain_id?: string;
  status?: string;
  latitude?: number;
  longitude?: number;
  pickup_address?: string;
  destination_address?: string;
  estimated_fare_paise?: number;
  estimated_distance_km?: number;
  ride?: ActiveRideRequest | CaptainActiveRide | null;
  [key: string]: unknown;
}

interface UseReisenSocketOptions {
  enabled?: boolean;
  onEvent?: (event: ReisenSocketEvent) => void;
}

const TERMINAL_RIDE_STATUSES = new Set([
  "COMPLETED",
  "CANCELLED_BY_PASSENGER",
  "CANCELLED_BY_CAPTAIN",
  "CANCELLED_BY_ADMIN",
  "EXPIRED",
  "NO_CAPTAIN_AVAILABLE",
]);

function isPassengerRidePayload(
  ride: ActiveRideRequest | CaptainActiveRide
): ride is ActiveRideRequest {
  return "passenger_id" in ride;
}

function isCaptainRidePayload(
  ride: ActiveRideRequest | CaptainActiveRide
): ride is CaptainActiveRide {
  return "passenger_masked_name" in ride;
}

export function useReisenSocket({
  enabled = true,
  onEvent,
}: UseReisenSocketOptions = {}) {
  const queryClient = useQueryClient();
  const [isConnected, setIsConnected] = React.useState(false);
  const [lastEvent, setLastEvent] = React.useState<ReisenSocketEvent | null>(
    null
  );

  const wsRef = React.useRef<WebSocket | null>(null);
  const onEventRef = React.useRef(onEvent);
  onEventRef.current = onEvent;

  const sendJson = React.useCallback((payload: Record<string, unknown>) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }, []);

  React.useEffect(() => {
    if (!enabled || typeof window === "undefined") return;
    if (!apiClient.getAccessToken()) return;

    let cancelled = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let attempt = 0;
    let hasConnectedOnce = false;
    let refreshedAfter4001 = false;
    let rejectedPermanently = false;

    const resyncLiveQueries = () => {
      queryClient.invalidateQueries({ queryKey: ["rides", "active"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "active-ride"] });
      queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "rides"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
    };

    const tryRefreshToken = async (): Promise<boolean> => {
      try {
        await apiClient.refreshSession();
        return true;
      } catch {
        return false;
      }
    };

    const connect = () => {
      if (cancelled) return;
      const freshToken = apiClient.getAccessToken();
      if (!freshToken) return;
      const wsUrl = `${getWsBaseUrl()}/api/v1/ws?token=${encodeURIComponent(
        freshToken
      )}`;

      try {
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;

        ws.onopen = () => {
          attempt = 0;
          refreshedAfter4001 = false;
          setIsConnected(true);
          if (hasConnectedOnce) {
            // Reconcile any events missed while disconnected
            resyncLiveQueries();
          }
          hasConnectedOnce = true;

          if (pingTimer) clearInterval(pingTimer);
          pingTimer = setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "ping" }));
            }
          }, 25000);
        };

        ws.onmessage = (msgEvent) => {
          try {
            const event = JSON.parse(msgEvent.data) as ReisenSocketEvent;
            setLastEvent(event);

            if (
              event.type === "new_ride_offer" ||
              event.type === "offer_taken"
            ) {
              queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
              queryClient.refetchQueries({
                queryKey: ["captain", "offers"],
                type: "active",
              });
            } else if (event.type === "ride_status_update") {
              const statusStr = String(event.status || "");
              if (TERMINAL_RIDE_STATUSES.has(statusStr)) {
                queryClient.setQueryData(["rides", "active"], null);
                queryClient.setQueryData(["captain", "active-ride"], null);
              } else if (event.ride) {
                if (isPassengerRidePayload(event.ride)) {
                  queryClient.setQueryData(["rides", "active"], event.ride);
                } else if (isCaptainRidePayload(event.ride)) {
                  queryClient.setQueryData(["captain", "active-ride"], event.ride);
                }
              }

              queryClient.invalidateQueries({ queryKey: ["rides", "active"] });
              queryClient.refetchQueries({
                queryKey: ["rides", "active"],
                type: "active",
              });
              queryClient.invalidateQueries({ queryKey: ["rides", "history"] });
              queryClient.invalidateQueries({
                queryKey: ["captain", "active-ride"],
              });
              queryClient.refetchQueries({
                queryKey: ["captain", "active-ride"],
                type: "active",
              });
              queryClient.invalidateQueries({ queryKey: ["captain", "offers"] });
              queryClient.invalidateQueries({ queryKey: ["captain", "rides"] });
              queryClient.invalidateQueries({
                queryKey: ["captain", "earnings"],
              });
              queryClient.invalidateQueries({
                queryKey: ["captain", "profile"],
              });
            } else if (
              (event.type === "captain_location" ||
                event.type === "ride:captain:location") &&
              typeof event.latitude === "number" &&
              typeof event.longitude === "number"
            ) {
              queryClient.setQueryData<ActiveRideRequest | null>(
                ["rides", "active"],
                (prev) => {
                  if (!prev || !prev.captain) return prev;
                  return {
                    ...prev,
                    captain: {
                      ...prev.captain,
                      current_latitude: event.latitude,
                      current_longitude: event.longitude,
                      location_updated_at:
                        typeof event.updated_at === "string"
                          ? event.updated_at
                          : new Date().toISOString(),
                      is_location_stale: Boolean(event.is_stale),
                    },
                  };
                }
              );
            } else if (event.type === "captain_status_updated") {
              queryClient.invalidateQueries({
                queryKey: ["captain", "profile"],
              });
              queryClient.refetchQueries({
                queryKey: ["captain", "profile"],
                type: "active",
              });
              queryClient.invalidateQueries({
                queryKey: ["captain", "documents"],
              });
            } else if (event.type === "admin_ride_update") {
              queryClient.invalidateQueries({ queryKey: ["admin", "rides"] });
              queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
            } else if (event.type === "admin_captain_update") {
              queryClient.invalidateQueries({ queryKey: ["admin", "captains"] });
              queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
            } else if (event.type === "admin_financial_update") {
              queryClient.invalidateQueries({ queryKey: ["admin", "financial"] });
              queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
            } else if (event.type === "captain_dispatch_updated") {
              queryClient.invalidateQueries({ queryKey: ["captain", "weekly-dispatch"] });
              queryClient.invalidateQueries({ queryKey: ["captain", "earnings"] });
              queryClient.invalidateQueries({ queryKey: ["captain", "profile"] });
            } else if (event.type === "notification") {
              queryClient.invalidateQueries({ queryKey: ["notifications"] });
              queryClient.invalidateQueries({ queryKey: ["support", "tickets"] });
            }

            onEventRef.current?.(event);
          } catch {
            // Ignore malformed JSON frames
          }
        };

        ws.onclose = async (closeEvent) => {
          setIsConnected(false);
          if (pingTimer) {
            clearInterval(pingTimer);
            pingTimer = null;
          }
          if (cancelled) return;

          if (closeEvent.code === 4003) {
            // Permanent authorization / origin rejection; never reconnect in a loop.
            rejectedPermanently = true;
            return;
          }

          if (closeEvent.code === 4001) {
            if (refreshedAfter4001) return;
            refreshedAfter4001 = true;
            const ok = await tryRefreshToken();
            if (ok && !cancelled) {
              reconnectTimer = setTimeout(connect, 250);
            }
            return;
          }

          const delay = Math.min(15000, 1000 * Math.pow(2, attempt));
          attempt += 1;
          reconnectTimer = setTimeout(connect, delay);
        };

        ws.onerror = () => {
          setIsConnected(false);
        };
      } catch {
        setIsConnected(false);
      }
    };

    const handleVisibilityOrOnline = () => {
      if (cancelled || rejectedPermanently || document.hidden) return;
      resyncLiveQueries();
      if (!wsRef.current || wsRef.current.readyState === WebSocket.CLOSED) {
        if (reconnectTimer) clearTimeout(reconnectTimer);
        connect();
      }
    };

    connect();
    document.addEventListener("visibilitychange", handleVisibilityOrOnline);
    window.addEventListener("online", handleVisibilityOrOnline);

    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", handleVisibilityOrOnline);
      window.removeEventListener("online", handleVisibilityOrOnline);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [enabled, queryClient]);

  return { isConnected, lastEvent, sendJson };
}
