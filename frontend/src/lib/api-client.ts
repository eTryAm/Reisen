/**
 * Centralized API client using Axios.
 *
 * Features:
 * - Automatically attaches Authorization header from stored access token
 * - Handles 401 responses by attempting token refresh
 * - Consistent error handling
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
    url.includes("/auth/refresh") ||
    url.includes("/auth/logout")
  );
}

function getLoginRedirectPath(): string {
  if (typeof window === "undefined") return "/";
  const path = window.location.pathname;
  if (path.startsWith("/auth/")) return path;
  if (path.startsWith("/admin")) return "/auth/admin";
  if (path.startsWith("/captain")) return "/auth/captain";
  if (path.startsWith("/ride") || path.startsWith("/profile")) {
    return "/auth/passenger";
  }
  return "/";
}

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

class ApiClient {
  private client: AxiosInstance;
  private isRefreshing = false;
  private failedQueue: Array<{
    resolve: (token: string) => void;
    reject: (err: unknown) => void;
  }> = [];

  constructor() {
    this.client = axios.create({
      baseURL: `${getApiBaseUrl()}/api/v1`,
      timeout: 45000,
      headers: { "Content-Type": "application/json" },
    });

    this.setupInterceptors();
  }

  private setupInterceptors() {
    // Request: attach token
    this.client.interceptors.request.use((config) => {
      const token = this.getAccessToken();
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    });

    // Response: handle 401
    this.client.interceptors.response.use(
      (response) => response,
      async (error: AxiosError) => {
        const original = error.config as RetryableRequestConfig | undefined;

        if (
          error.response?.status === 401 &&
          original &&
          !original._retry &&
          !isAuthEndpoint(original.url)
        ) {
          original._retry = true;

          if (this.isRefreshing) {
            return new Promise((resolve, reject) => {
              this.failedQueue.push({ resolve, reject });
            }).then((token) => {
              original.headers.Authorization = `Bearer ${token}`;
              return this.client(original);
            });
          }

          this.isRefreshing = true;

          try {
            const refreshToken = this.getRefreshToken();
            if (!refreshToken) throw new Error("No refresh token");

            const { data } = await axios.post<{ access_token: string }>(
              `${getApiBaseUrl()}/api/v1/auth/refresh`,
              { refresh_token: refreshToken },
              { timeout: 45000 }
            );

            this.setAccessToken(data.access_token);
            this.processQueue(null, data.access_token);
            original.headers.Authorization = `Bearer ${data.access_token}`;
            return this.client(original);
          } catch (err) {
            this.processQueue(err, null);
            this.clearTokens();
            if (typeof window !== "undefined") {
              const target = getLoginRedirectPath();
              if (!window.location.pathname.startsWith("/auth/")) {
                window.location.href = target;
              }
            }
            return Promise.reject(error);
          } finally {
            this.isRefreshing = false;
          }
        }

        return Promise.reject(error);
      }
    );
  }

  private processQueue(error: unknown, token: string | null) {
    this.failedQueue.forEach(({ resolve, reject }) => {
      if (error) reject(error);
      else resolve(token!);
    });
    this.failedQueue = [];
  }

  // Token management (localStorage — upgrade to httpOnly cookies in production)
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
    options?: { signal?: AbortSignal }
  ) =>
    this.client
      .get<T>(url, { params, signal: options?.signal })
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
      .post<T>(url, formData, { headers: { "Content-Type": "multipart/form-data" } })
      .then((r) => r.data);

  getBlob = (url: string, params?: Record<string, unknown>) =>
    this.client
      .get<Blob>(url, { params, responseType: "blob" })
      .then((r) => r.data);
}

export const apiClient = new ApiClient();
export default apiClient;
