/**
 * Centralized API client using Axios.
 *
 * Features:
 * - Automatically attaches Authorization header from stored access token
 * - Deduplicates sliding refresh-token exchanges on 401 or proactive startup restore
 * - Cold-start resilient: never wipes refresh tokens on transient network/5xx wakeups
 * - Type-safe request/response
 */

import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from "axios";
import { AuthTokens } from "@/types/auth";

export function getApiBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (configured && configured !== "/") {
    return configured.replace(/\/$/, "");
  }
  if (typeof window !== "undefined") {
    if (process.env.NODE_ENV === "production") {
      return window.location.origin;
    }
    return "http://127.0.0.1:8000";
  }
  return "http://127.0.0.1:8000";
}

export function getWsBaseUrl(): string {
  const configuredWs = (process.env.NEXT_PUBLIC_WS_URL || "").trim();
  if (configuredWs && configuredWs !== "/") {
    return configuredWs.replace(/^http/, "ws").replace(/\/$/, "");
  }
  const configuredApi = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (configuredApi && configuredApi !== "/") {
    return configuredApi.replace(/^http/, "ws").replace(/\/$/, "");
  }
  if (typeof window !== "undefined") {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    if (process.env.NODE_ENV === "production") {
      return `${proto}//${window.location.host}`;
    }
    return "ws://127.0.0.1:8000";
  }
  return "ws://127.0.0.1:8000";
}

function isAuthEndpoint(url?: string): boolean {
  if (!url) return false;
  return (
    url.includes("/auth/admin/login") ||
    url.includes("/auth/passenger/") ||
    url.includes("/auth/captain/") ||
    url.includes("/auth/provider/login") ||
    url.includes("/rentals/providers/activate") ||
    url.includes("/auth/providers") ||
    url.includes("/auth/refresh") ||
    url.includes("/auth/logout") ||
    url.includes("/public/analytics/unlock")
  );
}

function isJwtExpiringSoon(token: string, skewSeconds = 30): boolean {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return true;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const decoded = JSON.parse(atob(padded)) as { exp?: number };
    if (!decoded.exp) return false;
    return Date.now() / 1000 >= decoded.exp - skewSeconds;
  } catch {
    return true;
  }
}

function isInvalidSessionError(err: unknown): boolean {
  if (err instanceof Error && err.message === "No refresh token") {
    return true;
  }
  if (axios.isAxiosError(err)) {
    const status = err.response?.status;
    return status === 401 || status === 403;
  }
  return false;
}

function getLoginRedirectPath(): string {
  if (typeof window === "undefined") return "/";
  const path = window.location.pathname;
  if (path.startsWith("/auth/")) return path;
  if (path.startsWith("/admin")) return "/auth/admin";
  if (path.startsWith("/provider") && !path.startsWith("/provider/apply") && !path.startsWith("/provider/activate")) {
    return "/auth/provider";
  }
  if (path.startsWith("/captain")) return "/auth/captain";
  if (path.startsWith("/ride") || path.startsWith("/profile") || path.startsWith("/rentals")) {
    return "/auth/passenger";
  }
  return "/";
}

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
  _skipAuthRefresh?: boolean;
}

class ApiClient {
  private client: AxiosInstance;
  private refreshPromise: Promise<string> | null = null;

  constructor() {
    this.client = axios.create({
      baseURL: `${getApiBaseUrl()}/api/v1`,
      timeout: 45000,
      headers: { "Content-Type": "application/json" },
    });

    this.setupInterceptors();
  }

  private setupInterceptors() {
    // Request: attach token and clear default Content-Type for FormData so browser sets multipart boundary
    this.client.interceptors.request.use((config) => {
      const token = this.getAccessToken();
      if (token && !config.headers.Authorization) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      if (typeof FormData !== "undefined" && config.data instanceof FormData) {
        if (typeof config.headers.delete === "function") {
          config.headers.delete("Content-Type");
        } else {
          delete config.headers["Content-Type"];
        }
      }
      return config;
    });

    // Response: handle 401 with deduplicated refresh
    this.client.interceptors.response.use(
      (response) => response,
      async (error: AxiosError) => {
        const original = error.config as RetryableRequestConfig | undefined;

        if (
          error.response?.status === 401 &&
          original &&
          !original._retry &&
          !original._skipAuthRefresh &&
          !isAuthEndpoint(original.url)
        ) {
          original._retry = true;

          try {
            const accessToken = await this.refreshSession();
            original.headers.Authorization = `Bearer ${accessToken}`;
            return this.client(original);
          } catch (refreshErr) {
            if (isInvalidSessionError(refreshErr)) {
              this.clearTokens();
              if (typeof window !== "undefined") {
                const target = getLoginRedirectPath();
                if (!window.location.pathname.startsWith("/auth/")) {
                  window.location.href = target;
                }
              }
            }
            return Promise.reject(error);
          }
        }

        return Promise.reject(error);
      }
    );
  }

  refreshSession = async (): Promise<string> => {
    if (this.refreshPromise) {
      return this.refreshPromise;
    }

    this.refreshPromise = (async () => {
      const refreshToken = this.getRefreshToken();
      if (!refreshToken) {
        throw new Error("No refresh token");
      }
      const { data } = await axios.post<AuthTokens>(
        `${getApiBaseUrl()}/api/v1/auth/refresh`,
        { refresh_token: refreshToken },
        { timeout: 45000 }
      );
      this.setAccessToken(data.access_token);
      if (data.refresh_token) {
        this.setRefreshToken(data.refresh_token);
      }
      if (typeof window !== "undefined") {
        if (data.user_type) localStorage.setItem("user_type", data.user_type);
        if (data.user_id) localStorage.setItem("user_id", data.user_id);
      }
      return data.access_token;
    })();

    try {
      return await this.refreshPromise;
    } finally {
      this.refreshPromise = null;
    }
  };

  ensureValidSession = async (): Promise<boolean> => {
    const accessToken = this.getAccessToken();
    if (accessToken && !isJwtExpiringSoon(accessToken)) {
      return true;
    }
    const refreshToken = this.getRefreshToken();
    if (!refreshToken) {
      return false;
    }
    try {
      await this.refreshSession();
      return true;
    } catch (err) {
      if (isInvalidSessionError(err)) {
        this.clearTokens();
        return false;
      }
      // Keep session alive on transient Render cold starts / network blips
      return Boolean(this.getRefreshToken());
    }
  };

  getAccessToken = () =>
    typeof window !== "undefined" ? localStorage.getItem("access_token") : null;
  getRefreshToken = () =>
    typeof window !== "undefined" ? localStorage.getItem("refresh_token") : null;
  setAccessToken = (token: string) => {
    if (typeof window !== "undefined") localStorage.setItem("access_token", token);
  };
  setRefreshToken = (token: string) => {
    if (typeof window !== "undefined") localStorage.setItem("refresh_token", token);
  };
  clearTokens = () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      localStorage.removeItem("user_type");
      localStorage.removeItem("user_id");
      localStorage.removeItem("reisen-auth");
    }
  };

  setTokens = (tokens: AuthTokens) => {
    this.setAccessToken(tokens.access_token);
    this.setRefreshToken(tokens.refresh_token);
    if (typeof window !== "undefined") {
      localStorage.setItem("user_type", tokens.user_type);
      localStorage.setItem("user_id", tokens.user_id);
    }
  };

  // HTTP methods
  get = <T>(
    url: string,
    params?: Record<string, unknown>,
    options?: {
      signal?: AbortSignal;
      headers?: Record<string, string>;
      skipAuthRefresh?: boolean;
    }
  ) =>
    this.client
      .get<T>(url, {
        params,
        signal: options?.signal,
        headers: options?.headers,
        _skipAuthRefresh: options?.skipAuthRefresh,
      } as RetryableRequestConfig)
      .then((r) => r.data);

  post = <T>(url: string, data?: unknown) =>
    this.client.post<T>(url, data).then((r) => r.data);

  put = <T>(url: string, data?: unknown) =>
    this.client.put<T>(url, data).then((r) => r.data);

  patch = <T>(url: string, data?: unknown) =>
    this.client.patch<T>(url, data).then((r) => r.data);

  delete = <T>(url: string) =>
    this.client.delete<T>(url).then((r) => r.data);

  postForm = <T>(url: string, formData: FormData) =>
    this.client
      .post<T>(url, formData, { timeout: 90000 })
      .then((r) => r.data);

  putForm = <T>(url: string, formData: FormData) =>
    this.client
      .put<T>(url, formData, { timeout: 90000 })
      .then((r) => r.data);

  getBlob = (url: string, params?: Record<string, unknown>) =>
    this.client
      .get<Blob>(url, { params, responseType: "blob" })
      .then((r) => r.data);
}

export const apiClient = new ApiClient();
export default apiClient;
