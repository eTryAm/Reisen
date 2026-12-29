/* Production Service Worker for Reisen PWA
 * Strategy:
 * - Never intercept /api/, non-GET, or cross-origin requests.
 * - Network-First for HTML navigations so deployed updates & live Admin changes show immediately.
 * - Cache-First for immutable hashed Next.js assets (/_next/static/) and app icons (/icons/).
 * - Host-isolated Web Push display, expiry filtering, duplicate suppression, and safe click routing.
 */

const CACHE_NAME = "reisen-static-v3";
const CAPTAIN_HOSTNAME = "captain.reisen.youthempowerment.in";
const IS_CAPTAIN_HOST = self.location.hostname === CAPTAIN_HOSTNAME;

const CAPTAIN_BRAND_CONFIG = {
  title: "Reisen Captain",
  icon: "/icons/captain-icon-192.png",
  badge: "/icons/captain-icon-192.png",
  defaultRoute: "/captain",
  allowedPrefixes: ["/captain", "/auth/captain"],
};

const CUSTOMER_BRAND_CONFIG = {
  title: "Reisen",
  icon: "/icons/icon-192.png",
  badge: "/icons/icon-192.png",
  defaultRoute: "/ride",
  allowedPrefixes: ["/ride", "/rentals", "/cars", "/profile"],
};

const BRAND_CONFIG = IS_CAPTAIN_HOST ? CAPTAIN_BRAND_CONFIG : CUSTOMER_BRAND_CONFIG;

function resolveNotificationScope(data, eventType) {
  // The dedicated Captain subdomain is strictly Captain-only regardless of payload.
  if (IS_CAPTAIN_HOST) return "captain";
  const rawScope =
    data && typeof data.app_scope === "string"
      ? data.app_scope.trim().toLowerCase()
      : "";
  if (rawScope === "captain") return "captain";
  if (rawScope === "customer") return "customer";
  // Backwards compatibility for ride-offer payloads without explicit app_scope.
  if (eventType === "new_ride_offer") return "captain";
  return "customer";
}

function getBrandConfig(scope) {
  return scope === "captain" ? CAPTAIN_BRAND_CONFIG : CUSTOMER_BRAND_CONFIG;
}

const PRECACHE_URLS = IS_CAPTAIN_HOST
  ? [
      "/captain-manifest.json",
      "/icon.svg",
      "/icons/captain-icon-192.png",
      "/icons/captain-icon-512.png",
      "/icons/captain-icon-maskable-512.png",
    ]
  : [
      "/",
      "/manifest.json",
      "/icon.svg",
      "/icons/icon-192.png",
      "/icons/icon-512.png",
    ];

const SEEN_DELIVERY_IDS = new Map();
const MAX_SEEN_DELIVERIES = 200;
const SEEN_TTL_MS = 10 * 60 * 1000;

function matchesAllowedPrefix(pathname, prefix) {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

function sanitizeNotificationRoute(rawRoute, brandConfig = BRAND_CONFIG) {
  if (typeof rawRoute !== "string") return brandConfig.defaultRoute;
  const trimmed = rawRoute.trim();
  if (
    !trimmed ||
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.includes("\\") ||
    trimmed.includes("://") ||
    /[\r\n\0]/.test(trimmed)
  ) {
    return brandConfig.defaultRoute;
  }
  try {
    const parsed = new URL(trimmed, self.location.origin);
    if (parsed.origin !== self.location.origin) {
      return brandConfig.defaultRoute;
    }
    const allowed = brandConfig.allowedPrefixes.some((prefix) =>
      matchesAllowedPrefix(parsed.pathname, prefix)
    );
    if (!allowed) {
      return brandConfig.defaultRoute;
    }
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return brandConfig.defaultRoute;
  }
}

function parseTimestampMs(raw) {
  if (raw === undefined || raw === null || raw === "") return null;
  if (typeof raw === "number" && Number.isFinite(raw)) {
    return raw < 1e12 ? raw * 1000 : raw;
  }
  if (typeof raw === "string") {
    const trimmed = raw.trim();
    if (!trimmed) return null;
    if (/^\d+(?:\.\d+)?$/.test(trimmed)) {
      const num = Number(trimmed);
      return Number.isFinite(num) ? (num < 1e12 ? num * 1000 : num) : null;
    }
    const parsed = Date.parse(trimmed);
    return Number.isNaN(parsed) ? null : parsed;
  }
  return null;
}

function isPayloadExpired(payload, nowMs = Date.now()) {
  const data = payload && typeof payload.data === "object" && payload.data ? payload.data : {};
  const expiresMs = parseTimestampMs(data.expires_at ?? payload.expires_at);
  if (expiresMs === null) return false;
  return expiresMs <= nowMs;
}

function pruneSeenDeliveries(nowMs) {
  for (const [key, seenAt] of SEEN_DELIVERY_IDS.entries()) {
    if (nowMs - seenAt > SEEN_TTL_MS) {
      SEEN_DELIVERY_IDS.delete(key);
    }
  }
  while (SEEN_DELIVERY_IDS.size > MAX_SEEN_DELIVERIES) {
    const oldestKey = SEEN_DELIVERY_IDS.keys().next().value;
    if (oldestKey === undefined) break;
    SEEN_DELIVERY_IDS.delete(oldestKey);
  }
}

function markDeliverySeenIfNew(deliveryId, nowMs = Date.now()) {
  if (!deliveryId) return true;
  pruneSeenDeliveries(nowMs);
  if (SEEN_DELIVERY_IDS.has(deliveryId)) {
    return false;
  }
  SEEN_DELIVERY_IDS.set(deliveryId, nowMs);
  return true;
}

function parsePushPayload(event) {
  if (!event || !event.data) {
    return { title: BRAND_CONFIG.title, body: "", data: {} };
  }
  try {
    const parsed = event.data.json();
    if (parsed && typeof parsed === "object") {
      return parsed;
    }
  } catch {
    // Fallback to plain text payload below.
  }
  try {
    const text = event.data.text();
    return { title: BRAND_CONFIG.title, body: typeof text === "string" ? text : "", data: {} };
  } catch {
    return { title: BRAND_CONFIG.title, body: "", data: {} };
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) =>
        Promise.all(
          PRECACHE_URLS.map((assetUrl) =>
            fetch(assetUrl)
              .then((response) => {
                if (response && response.ok && !response.redirected) {
                  return cache.put(assetUrl, response);
                }
                return undefined;
              })
              .catch(() => undefined)
          )
        )
      )
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key !== CACHE_NAME)
            .map((staleKey) => caches.delete(staleKey))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("push", (event) => {
  event.waitUntil(
    (async () => {
      const payload = parsePushPayload(event);
      const nowMs = Date.now();
      if (isPayloadExpired(payload, nowMs)) {
        return;
      }

      const data =
        payload && typeof payload.data === "object" && payload.data
          ? payload.data
          : {};
      const deliveryId =
        typeof data.delivery_id === "string" && data.delivery_id.trim()
          ? data.delivery_id.trim()
          : typeof payload.delivery_id === "string" && payload.delivery_id.trim()
          ? payload.delivery_id.trim()
          : "";

      if (!markDeliverySeenIfNew(deliveryId, nowMs)) {
        return;
      }

      const eventType =
        typeof data.event_type === "string" ? data.event_type.trim() : "";
      const notificationScope = resolveNotificationScope(data, eventType);
      const notificationBrand = getBrandConfig(notificationScope);
      const rawTag =
        (typeof payload.tag === "string" && payload.tag.trim()) ||
        (typeof data.tag === "string" && data.tag.trim()) ||
        deliveryId ||
        (eventType ? `reisen-${eventType}` : "reisen-update");
      const tag = rawTag.slice(0, 120);

      if (deliveryId && self.registration && typeof self.registration.getNotifications === "function") {
        try {
          const existing = await self.registration.getNotifications({ tag });
          const duplicate = existing.some(
            (n) => n && n.data && n.data.delivery_id === deliveryId
          );
          if (duplicate) return;
        } catch {
          // Ignore getNotifications failures and proceed to display.
        }
      }

      const title =
        typeof payload.title === "string" && payload.title.trim()
          ? payload.title.trim().slice(0, 100)
          : notificationBrand.title;
      const body =
        typeof payload.body === "string" ? payload.body.trim().slice(0, 240) : "";
      const safeRoute = sanitizeNotificationRoute(
        data.route ?? payload.route,
        notificationBrand
      );
      const isUrgentOffer =
        notificationScope === "captain" && eventType === "new_ride_offer";

      const options = {
        body,
        icon: notificationBrand.icon,
        badge: notificationBrand.badge,
        tag,
        renotify: isUrgentOffer || Boolean(deliveryId),
        requireInteraction: isUrgentOffer,
        vibrate: isUrgentOffer ? [200, 100, 200, 100, 300] : [120, 60, 120],
        data: {
          route: safeRoute,
          event_type: eventType,
          delivery_id: deliveryId,
          app_scope: notificationScope,
        },
      };

      await self.registration.showNotification(title, options);
    })()
  );
});

self.addEventListener("notificationclick", (event) => {
  if (event.notification && typeof event.notification.close === "function") {
    event.notification.close();
  }

  const notificationData =
    event.notification && event.notification.data
      ? event.notification.data
      : {};
  const notificationScope = resolveNotificationScope(
    notificationData,
    typeof notificationData.event_type === "string"
      ? notificationData.event_type.trim()
      : ""
  );
  const notificationBrand = getBrandConfig(notificationScope);
  const rawRoute = notificationData.route;
  const safePath = sanitizeNotificationRoute(rawRoute, notificationBrand);
  const targetUrl = new URL(safePath, self.location.origin).href;

  event.waitUntil(
    (async () => {
      const windowClients = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      });

      for (const client of windowClients) {
        try {
          const clientUrl = new URL(client.url);
          if (clientUrl.origin !== self.location.origin) continue;
          const matchesPortal = notificationBrand.allowedPrefixes.some((prefix) =>
            matchesAllowedPrefix(clientUrl.pathname, prefix)
          );
          if (!matchesPortal) continue;

          if (client.url !== targetUrl && typeof client.navigate === "function") {
            await client.navigate(targetUrl).catch(() => undefined);
          }
          if (typeof client.focus === "function") {
            await client.focus();
          }
          return;
        } catch {
          continue;
        }
      }

      if (self.clients && typeof self.clients.openWindow === "function") {
        await self.clients.openWindow(targetUrl);
      }
    })()
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;

  // Navigation / HTML pages: strictly Network-First so admin updates & deployments take effect immediately
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request, { cache: "no-store" })
        .then((response) => {
          // Never cache redirected navigations (e.g., Captain `/` -> `/captain`) as an offline homepage.
          if (
            !IS_CAPTAIN_HOST &&
            response &&
            response.ok &&
            !response.redirected &&
            url.pathname === "/"
          ) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put("/", copy));
          }
          return response;
        })
        .catch(() =>
          caches.match(request).then((cached) => {
            if (cached) return cached;
            if (IS_CAPTAIN_HOST) return Response.error();
            return caches.match("/").then((root) => root || Response.error());
          })
        )
    );
    return;
  }

  // Immutable Next static bundles & app icons: Stale-While-Revalidate / Cache-First
  if (
    url.pathname.startsWith("/_next/static/") ||
    url.pathname.startsWith("/icons/") ||
    url.pathname === "/icon.svg"
  ) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached;
        return fetch(request).then((response) => {
          if (response && response.ok && !response.redirected) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return response;
        });
      })
    );
  }
});
