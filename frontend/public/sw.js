/* Production Service Worker for Reisen PWA
 * Strategy:
 * - Never intercept /api/, non-GET, or cross-origin requests.
 * - Network-First for HTML navigations so deployed updates & live Admin changes show immediately.
 * - Cache-First for immutable hashed Next.js assets (/_next/static/) and app icons (/icons/).
 */

const CACHE_NAME = "reisen-static-v2";
const CAPTAIN_HOSTNAME = "captain.reisen.youthempowerment.in";
const IS_CAPTAIN_HOST = self.location.hostname === CAPTAIN_HOSTNAME;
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
