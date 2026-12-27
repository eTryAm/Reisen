/**
 * Hostname constants and route policy helpers shared by Edge middleware
 * and client navigation so Customer and Captain origins stay strictly isolated.
 */

export const CUSTOMER_HOSTNAME = "reisen.youthempowerment.in";
export const CUSTOMER_ORIGIN = `https://${CUSTOMER_HOSTNAME}`;
export const CUSTOMER_PACKAGE_NAME = "in.youthempowerment.reisen";
export const CAPTAIN_HOSTNAME = "captain.reisen.youthempowerment.in";
export const CAPTAIN_ORIGIN = `https://${CAPTAIN_HOSTNAME}`;
export const CAPTAIN_PACKAGE_NAME = "in.youthempowerment.reisen.captain";
export const CAPTAIN_MANIFEST_PATH = "/captain-manifest.json";
export const ASSETLINKS_PATH = "/.well-known/assetlinks.json";
export const ASSETLINKS_RELATION = "delegate_permission/common.handle_all_urls";

const SHA256_FINGERPRINT_PATTERN = /^(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}$/;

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
  if (trimmed.includes(":")) {
    const match = /^([^:]+):([1-9]\d{0,4})$/.exec(trimmed);
    if (!match) return "";
    const port = Number(match[2]);
    if (port < 1 || port > 65535) return "";
    return match[1];
  }
  return trimmed;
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

export interface AssetLinkStatement {
  relation: [typeof ASSETLINKS_RELATION];
  target: {
    namespace: "android_app";
    package_name: string;
    sha256_cert_fingerprints: string[];
  };
}

export interface AssetLinksHostTarget {
  host: typeof CUSTOMER_HOSTNAME | typeof CAPTAIN_HOSTNAME;
  packageName: typeof CUSTOMER_PACKAGE_NAME | typeof CAPTAIN_PACKAGE_NAME;
}

export type AssetLinksResolution =
  | {
      status: 200;
      host: typeof CUSTOMER_HOSTNAME | typeof CAPTAIN_HOSTNAME;
      packageName: typeof CUSTOMER_PACKAGE_NAME | typeof CAPTAIN_PACKAGE_NAME;
      body: AssetLinkStatement[];
    }
  | {
      status: 404;
      host: string | null;
      reason: "unrecognized_host" | "missing_env" | "invalid_fingerprint";
    };

/** Map a normalized request host strictly to its corresponding Android app package. */
export function resolveAssetLinksHostTarget(
  rawHost?: string | null
): AssetLinksHostTarget | null {
  const host = normalizeHostname(rawHost);
  if (host === CUSTOMER_HOSTNAME) {
    return {
      host: CUSTOMER_HOSTNAME,
      packageName: CUSTOMER_PACKAGE_NAME,
    };
  }
  if (host === CAPTAIN_HOSTNAME) {
    return {
      host: CAPTAIN_HOSTNAME,
      packageName: CAPTAIN_PACKAGE_NAME,
    };
  }
  return null;
}

/**
 * Parse and strictly validate comma-separated SHA-256 certificate fingerprints.
 * Fails closed if the variable is empty or if any entry is malformed.
 */
export function parseAssetLinksFingerprints(
  raw?: string | null
):
  | { valid: true; fingerprints: string[] }
  | { valid: false; reason: "missing_env" | "invalid_fingerprint" } {
  if (raw == null || raw.trim() === "") {
    return { valid: false, reason: "missing_env" };
  }

  const seen = new Set<string>();
  const fingerprints: string[] = [];

  for (const part of raw.split(",")) {
    const candidate = part.trim();
    if (!candidate || !SHA256_FINGERPRINT_PATTERN.test(candidate)) {
      return { valid: false, reason: "invalid_fingerprint" };
    }
    const normalized = candidate.toUpperCase();
    if (!seen.has(normalized)) {
      seen.add(normalized);
      fingerprints.push(normalized);
    }
  }

  if (fingerprints.length === 0) {
    return { valid: false, reason: "missing_env" };
  }

  return { valid: true, fingerprints };
}

/** Build the host-isolated Digital Asset Links response for `/.well-known/assetlinks.json`. */
export function resolveAssetLinksForHost(
  rawHost: string | null | undefined,
  rawCustomerEnv?: string | null,
  rawCaptainEnv?: string | null
): AssetLinksResolution {
  const target = resolveAssetLinksHostTarget(rawHost);
  if (!target) {
    return { status: 404, host: null, reason: "unrecognized_host" };
  }

  const rawEnv =
    target.host === CUSTOMER_HOSTNAME ? rawCustomerEnv : rawCaptainEnv;
  const parsed = parseAssetLinksFingerprints(rawEnv);
  if (!parsed.valid) {
    return { status: 404, host: target.host, reason: parsed.reason };
  }

  return {
    status: 200,
    host: target.host,
    packageName: target.packageName,
    body: [
      {
        relation: [ASSETLINKS_RELATION],
        target: {
          namespace: "android_app",
          package_name: target.packageName,
          sha256_cert_fingerprints: parsed.fingerprints,
        },
      },
    ],
  };
}
