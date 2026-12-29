/**
 * Client-side VAPID Web Push subscription manager for Reisen Customer and Captain.
 *
 * Security & privacy invariants:
 * - Never calls `Notification.requestPermission()` automatically; only
 *   `subscribeToWebPush()` (invoked by an explicit user tap) may request permission.
 * - Strictly enforces role <-> host <-> `app_scope` consistency:
 *   - `captain.reisen.youthempowerment.in` allows Captain accounts only.
 *   - `reisen.youthempowerment.in` supports both Customer (`/ride`) and Captain (`/captain`)
 *     portals while the backend derives `app_scope` strictly from the authenticated JWT role.
 * - Reuses the existing backend APIs under `/api/v1/notifications/push/*` and
 *   `/api/v1/auth/logout` (`push_token` revocation).
 * - Never stores raw push endpoints, keys, or secrets in localStorage.
 */

import { apiClient } from "@/lib/api-client";
import {
  CUSTOMER_HOSTNAME,
  isCaptainHostname,
  normalizeHostname,
} from "@/lib/captain-routing";

export type PushAppScope = "customer" | "captain";
export type PushPermissionState = NotificationPermission | "unsupported";

export interface PushBackendConfig {
  fcm_enabled: boolean;
  web_push_enabled: boolean;
  vapid_public_key: string | null;
  environment: string;
}

export interface PushSubscriptionPayload {
  provider: "web_push";
  platform: "web";
  endpoint_or_token: string;
  p256dh: string;
  auth_secret: string;
  app_version: string;
  device_label: string;
}

export interface PushStatusSnapshot {
  supported: boolean;
  backendEnabled: boolean;
  environment: string | null;
  permission: PushPermissionState;
  subscribed: boolean;
  appScope: PushAppScope | null;
  reason: string | null;
}

const SW_READY_TIMEOUT_MS = 3000;
const APP_VERSION = "1.0.0";

function withTimeout<T>(promise: Promise<T>, ms: number, fallback: T): Promise<T> {
  return new Promise((resolve) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        resolve(fallback);
      }
    }, ms);
    promise
      .then((value) => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          resolve(value);
        }
      })
      .catch(() => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          resolve(fallback);
        }
      });
  });
}

export function isWebPushSupported(): boolean {
  if (typeof window === "undefined") return false;
  return (
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window &&
    Boolean(window.isSecureContext)
  );
}

/**
 * Derive the allowed push `app_scope` from authenticated `userType` and current hostname.
 * Returns `null` for unsupported roles (e.g., admin/car_provider) or cross-host mismatches.
 */
export function resolveExpectedAppScope(
  userType: string | null | undefined,
  hostname: string
): PushAppScope | null {
  const host = normalizeHostname(hostname);
  const role = (userType || "").trim().toLowerCase();

  if (role !== "passenger" && role !== "captain") {
    return null;
  }

  if (isCaptainHostname(host)) {
    return role === "captain" ? "captain" : null;
  }

  if (host === CUSTOMER_HOSTNAME) {
    return role === "captain" ? "captain" : "customer";
  }

  // Local / preview non-production hosts allow matching the authenticated role explicitly.
  if (host === "localhost" || host === "127.0.0.1" || host.endsWith(".vercel.app")) {
    return role === "captain" ? "captain" : "customer";
  }

  return null;
}

export function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const cleaned = (base64String || "").trim();
  if (!cleaned) {
    throw new Error("Missing VAPID public key");
  }
  const padding = "=".repeat((4 - (cleaned.length % 4)) % 4);
  const base64 = (cleaned + padding).replace(/-/g, "+").replace(/_/g, "/");
  const binary =
    typeof atob === "function"
      ? atob(base64)
      : Buffer.from(base64, "base64").toString("binary");
  const output = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    output[i] = binary.charCodeAt(i);
  }
  return output;
}

export function arrayBufferToBase64Url(buffer: ArrayBuffer | null): string {
  if (!buffer || buffer.byteLength === 0) return "";
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  const base64 =
    typeof btoa === "function"
      ? btoa(binary)
      : Buffer.from(bytes).toString("base64");
  return base64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

export function serializePushSubscription(
  sub: PushSubscription,
  appScope: PushAppScope
): PushSubscriptionPayload {
  const endpoint = (sub.endpoint || "").trim();
  if (!endpoint) {
    throw new Error("Push subscription is missing an endpoint");
  }
  const p256dh = arrayBufferToBase64Url(sub.getKey("p256dh"));
  const authSecret = arrayBufferToBase64Url(sub.getKey("auth"));
  if (!p256dh || !authSecret) {
    throw new Error("Push subscription is missing encryption keys");
  }
  return {
    provider: "web_push",
    platform: "web",
    endpoint_or_token: endpoint,
    p256dh,
    auth_secret: authSecret,
    app_version: APP_VERSION,
    device_label:
      appScope === "captain" ? "Reisen Captain Web" : "Reisen Customer Web",
  };
}

function subscriptionMatchesVapidKey(
  sub: PushSubscription,
  expectedKey: Uint8Array
): boolean {
  const rawExisting = sub.options?.applicationServerKey;
  if (!rawExisting || rawExisting.byteLength === 0) return false;
  const existingBytes = new Uint8Array(rawExisting);
  if (existingBytes.length !== expectedKey.length) return false;
  for (let i = 0; i < existingBytes.length; i += 1) {
    if (existingBytes[i] !== expectedKey[i]) return false;
  }
  return true;
}

async function getServiceWorkerRegistration(
  registerIfMissing = false,
  waitForReady = true
): Promise<ServiceWorkerRegistration | null> {
  if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) {
    return null;
  }
  try {
    const existing = await navigator.serviceWorker.getRegistration("/");
    if (existing) return existing;
    if (!registerIfMissing) {
      if (!waitForReady) return null;
      return await withTimeout(
        navigator.serviceWorker.ready,
        SW_READY_TIMEOUT_MS,
        null
      );
    }
    const registered = await navigator.serviceWorker.register("/sw.js", {
      scope: "/",
      updateViaCache: "none",
    });
    return (
      (await withTimeout(
        navigator.serviceWorker.ready,
        SW_READY_TIMEOUT_MS,
        registered
      )) || registered
    );
  } catch {
    return null;
  }
}

export async function fetchPushConfig(): Promise<PushBackendConfig> {
  return apiClient.get<PushBackendConfig>("/notifications/push/config");
}

/**
 * Read current permission + subscription status without requesting permission.
 */
export async function getPushStatus(
  userType: string | null | undefined
): Promise<PushStatusSnapshot> {
  const supported = isWebPushSupported();
  const appScope =
    typeof window !== "undefined"
      ? resolveExpectedAppScope(userType, window.location.hostname)
      : null;

  if (!supported) {
    return {
      supported: false,
      backendEnabled: false,
      environment: null,
      permission: "unsupported",
      subscribed: false,
      appScope,
      reason: "unsupported_browser",
    };
  }

  const permission: PushPermissionState = Notification.permission;
  if (!appScope) {
    return {
      supported: true,
      backendEnabled: false,
      environment: null,
      permission,
      subscribed: false,
      appScope: null,
      reason: "scope_mismatch",
    };
  }

  let cfg: PushBackendConfig | null = null;
  try {
    cfg = await fetchPushConfig();
  } catch {
    return {
      supported: true,
      backendEnabled: false,
      environment: null,
      permission,
      subscribed: false,
      appScope,
      reason: "config_unavailable",
    };
  }

  const backendEnabled = Boolean(cfg.web_push_enabled && cfg.vapid_public_key);
  let subscribed = false;
  if (permission === "granted") {
    const reg = await getServiceWorkerRegistration(false);
    const sub = await reg?.pushManager.getSubscription().catch(() => null);
    subscribed = Boolean(sub);
  }

  return {
    supported: true,
    backendEnabled,
    environment: cfg.environment,
    permission,
    subscribed,
    appScope,
    reason: !backendEnabled
      ? "disabled_on_server"
      : permission === "denied"
      ? "permission_denied"
      : null,
  };
}

/**
 * Explicit user-initiated Web Push subscription flow.
 * Must only be invoked inside a direct user interaction handler.
 */
export async function subscribeToWebPush(
  userType: string | null | undefined
): Promise<PushStatusSnapshot> {
  if (!isWebPushSupported()) {
    return {
      supported: false,
      backendEnabled: false,
      environment: null,
      permission: "unsupported",
      subscribed: false,
      appScope: null,
      reason: "unsupported_browser",
    };
  }

  const appScope = resolveExpectedAppScope(userType, window.location.hostname);
  if (!appScope) {
    return {
      supported: true,
      backendEnabled: false,
      environment: null,
      permission: Notification.permission,
      subscribed: false,
      appScope: null,
      reason: "scope_mismatch",
    };
  }

  const cfg = await fetchPushConfig();
  if (!cfg.web_push_enabled || !cfg.vapid_public_key) {
    return {
      supported: true,
      backendEnabled: false,
      environment: cfg.environment,
      permission: Notification.permission,
      subscribed: false,
      appScope,
      reason: "disabled_on_server",
    };
  }

  let permission: NotificationPermission = Notification.permission;
  if (permission === "default") {
    permission = await Notification.requestPermission();
  }
  if (permission !== "granted") {
    return {
      supported: true,
      backendEnabled: true,
      environment: cfg.environment,
      permission,
      subscribed: false,
      appScope,
      reason: "permission_denied",
    };
  }

  const reg = await getServiceWorkerRegistration(true);
  if (!reg) {
    return {
      supported: true,
      backendEnabled: true,
      environment: cfg.environment,
      permission,
      subscribed: false,
      appScope,
      reason: "service_worker_unavailable",
    };
  }

  let expectedKey: Uint8Array;
  try {
    expectedKey = urlBase64ToUint8Array(cfg.vapid_public_key);
  } catch {
    return {
      supported: true,
      backendEnabled: false,
      environment: cfg.environment,
      permission,
      subscribed: false,
      appScope,
      reason: "invalid_vapid_key",
    };
  }

  let sub = await reg.pushManager.getSubscription();
  if (sub && !subscriptionMatchesVapidKey(sub, expectedKey)) {
    const unsubscribed = await sub.unsubscribe().catch(() => false);
    if (!unsubscribed) {
      return {
        supported: true,
        backendEnabled: true,
        environment: cfg.environment,
        permission,
        subscribed: false,
        appScope,
        reason: "resubscribe_failed",
      };
    }
    sub = null;
  }

  if (!sub) {
    try {
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: expectedKey as BufferSource,
      });
    } catch {
      return {
        supported: true,
        backendEnabled: true,
        environment: cfg.environment,
        permission,
        subscribed: false,
        appScope,
        reason: "subscribe_failed",
      };
    }
  }

  const payload = serializePushSubscription(sub, appScope);
  await apiClient.post("/notifications/push/subscriptions", payload);

  return {
    supported: true,
    backendEnabled: true,
    environment: cfg.environment,
    permission: "granted",
    subscribed: true,
    appScope,
    reason: null,
  };
}

/**
 * Re-register an already-existing browser subscription for the newly signed-in user.
 * Never prompts for permission and never creates a brand-new subscription silently.
 */
export async function syncExistingPushSubscription(
  userType: string | null | undefined
): Promise<boolean> {
  if (!isWebPushSupported()) return false;
  if (Notification.permission !== "granted") return false;

  const appScope = resolveExpectedAppScope(userType, window.location.hostname);
  if (!appScope) return false;

  try {
    const cfg = await fetchPushConfig();
    if (!cfg.web_push_enabled || !cfg.vapid_public_key) return false;

    const reg = await getServiceWorkerRegistration(false);
    if (!reg) return false;

    const sub = await reg.pushManager.getSubscription();
    if (!sub) return false;

    const payload = serializePushSubscription(sub, appScope);
    await apiClient.post("/notifications/push/subscriptions", payload);
    return true;
  } catch {
    return false;
  }
}

export async function getCurrentPushEndpoint(): Promise<string | null> {
  if (!isWebPushSupported()) return null;
  if (Notification.permission !== "granted") return null;
  const reg = await getServiceWorkerRegistration(false, false);
  if (!reg) return null;
  const sub = await withTimeout(
    reg.pushManager.getSubscription(),
    SW_READY_TIMEOUT_MS,
    null
  );
  return sub?.endpoint || null;
}

export async function unsubscribeLocalPushSubscription(): Promise<void> {
  if (!isWebPushSupported()) return;
  if (Notification.permission !== "granted") return;
  const reg = await getServiceWorkerRegistration(false, false);
  if (!reg) return;
  const sub = await withTimeout(
    reg.pushManager.getSubscription(),
    SW_READY_TIMEOUT_MS,
    null
  );
  if (!sub) return;
  await withTimeout(sub.unsubscribe(), SW_READY_TIMEOUT_MS, false);
}
