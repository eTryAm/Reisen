/**
 * Strict, host-isolated Digital Asset Links helpers for the Reisen Customer Android TWA.
 */

export const CUSTOMER_HOSTNAME = "reisen.youthempowerment.in";
export const CUSTOMER_PACKAGE_NAME = "in.youthempowerment.reisen";
export const ASSETLINKS_PATH = "/.well-known/assetlinks.json";
export const ASSETLINKS_RELATION = "delegate_permission/common.handle_all_urls";

const SHA256_FINGERPRINT_PATTERN = /^(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}$/;

export interface CustomerAssetLinkStatement {
  relation: [typeof ASSETLINKS_RELATION];
  target: {
    namespace: "android_app";
    package_name: typeof CUSTOMER_PACKAGE_NAME;
    sha256_cert_fingerprints: string[];
  };
}

export type CustomerAssetLinksResolution =
  | {
      status: 200;
      body: CustomerAssetLinkStatement[];
    }
  | {
      status: 404;
      reason: "unrecognized_host" | "missing_env" | "invalid_fingerprint";
    };

/**
 * Normalize a single `Host` header value without trusting multi-value lists.
 * Accepts hostnames without a port or with a valid integer port in 1..65535 (no leading zeros).
 */
export function normalizeCustomerHostname(rawHost?: string | null): string {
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

/**
 * Parse and strictly validate comma-separated SHA-256 certificate fingerprints.
 * Fails closed if the variable is empty or if any entry is empty or malformed.
 */
export function parseCustomerAssetLinksFingerprints(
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

/** Build the Customer-only Digital Asset Links response for `reisen.youthempowerment.in`. */
export function resolveCustomerAssetLinks(
  rawHost: string | null | undefined,
  rawCustomerEnv?: string | null
): CustomerAssetLinksResolution {
  if (normalizeCustomerHostname(rawHost) !== CUSTOMER_HOSTNAME) {
    return { status: 404, reason: "unrecognized_host" };
  }

  const parsed = parseCustomerAssetLinksFingerprints(rawCustomerEnv);
  if (!parsed.valid) {
    return { status: 404, reason: parsed.reason };
  }

  return {
    status: 200,
    body: [
      {
        relation: [ASSETLINKS_RELATION],
        target: {
          namespace: "android_app",
          package_name: CUSTOMER_PACKAGE_NAME,
          sha256_cert_fingerprints: parsed.fingerprints,
        },
      },
    ],
  };
}
