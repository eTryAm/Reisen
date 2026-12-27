/**
 * Hostname constants and route policy helpers shared by Edge middleware
 * and client navigation so Customer and Captain origins stay strictly isolated.
 */

export const CUSTOMER_HOSTNAME = "reisen.youthempowerment.in";
export const CUSTOMER_ORIGIN = `https://${CUSTOMER_HOSTNAME}`;
export const CAPTAIN_HOSTNAME = "captain.reisen.youthempowerment.in";
export const CAPTAIN_ORIGIN = `https://${CAPTAIN_HOSTNAME}`;
export const CAPTAIN_MANIFEST_PATH = "/captain-manifest.json";

const BLOCKED_PORTAL_PREFIXES = [
  "/admin",
  "/auth/admin",
  "/provider",
  "/auth/provider",
  "/analytics",
];

const CUSTOMER_PORTAL_PREFIXES = [
  "/ride",
  "/cars",
  "/rentals",
  "/profile",
  "/auth/passenger",
];

const ALLOWED_CAPTAIN_PREFIXES = [
  "/captain",
  "/auth/captain",
  "/privacy",
  "/terms",
  "/icons",
  "/.well-known",
  "/api",
  "/_next",
];

const ALLOWED_CAPTAIN_EXACT = new Set([
  CAPTAIN_MANIFEST_PATH,
  "/icon.svg",
  "/sw.js",
  "/favicon.ico",
]);

function matchesPrefix(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

/** Parse and normalize a single `Host` header value without trusting multi-value lists. */
export function normalizeHostname(rawHost?: string | null): string {
  if (!rawHost) return "";
  const trimmed = rawHost.trim().toLowerCase();
  if (
    !trimmed ||
    trimmed.includes(",") ||
    trimmed.includes("@") ||
    trimmed.includes("/") ||
    trimmed.includes("\\") ||
    /\s/.test(trimmed)
  ) {
    return "";
  }
  const withoutPort = trimmed.replace(/:\d+$/, "");
  return withoutPort;
}

/** Strict hostname check for the dedicated Captain subdomain. */
export function isCaptainHostname(rawHost?: string | null): boolean {
  return normalizeHostname(rawHost) === CAPTAIN_HOSTNAME;
}

/** Only permit single-origin relative paths when redirecting to the Customer origin. */
export function sanitizeRedirectPath(pathname: string, search = ""): string {
  if (
    !pathname.startsWith("/") ||
    pathname.startsWith("//") ||
    pathname.includes("\\") ||
    pathname.includes("://") ||
    /[\r\n\0]/.test(pathname) ||
    /[\r\n\0]/.test(search)
  ) {
    return "/";
  }
  return `${pathname}${search}`;
}

export type CaptainRouteAction =
  | { type: "redirect"; location: string; status: 307 }
  | { type: "rewrite"; pathname: string }
  | { type: "robots" }
  | { type: "not_found" }
  | { type: "allow" };

/** Decide how a request arriving on `captain.reisen.youthempowerment.in` must be handled. */
export function resolveCaptainRouteAction(
  pathname: string,
  search = ""
): CaptainRouteAction {
  if (pathname === "/") {
    return { type: "redirect", location: "/captain", status: 307 };
  }

  if (pathname === "/manifest.json") {
    return { type: "rewrite", pathname: CAPTAIN_MANIFEST_PATH };
  }

  if (pathname === "/robots.txt") {
    return { type: "robots" };
  }

  if (pathname === "/sitemap.xml") {
    return { type: "not_found" };
  }

  if (ALLOWED_CAPTAIN_EXACT.has(pathname)) {
    return { type: "allow" };
  }

  if (ALLOWED_CAPTAIN_PREFIXES.some((prefix) => matchesPrefix(pathname, prefix))) {
    return { type: "allow" };
  }

  if (BLOCKED_PORTAL_PREFIXES.some((prefix) => matchesPrefix(pathname, prefix))) {
    return { type: "not_found" };
  }

  if (CUSTOMER_PORTAL_PREFIXES.some((prefix) => matchesPrefix(pathname, prefix))) {
    return {
      type: "redirect",
      location: `${CUSTOMER_ORIGIN}${sanitizeRedirectPath(pathname, search)}`,
      status: 307,
    };
  }

  // Default-deny unknown routes so no unintended portal leaks on the Captain host.
  return { type: "not_found" };
}
