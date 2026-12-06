const CACHE_NAME = "verdantiq-pwa-v11";
const SHELL_ASSETS = [
  "/",
  "/static/css/tokens.css",
  "/static/css/liquid-glass.css",
  "/static/css/layout.css",
  "/static/js/api.js",
  "/static/js/app.js",
  "/static/js/charts.js",
  "/static/js/glass-fx.js",
  "/static/images/bg-sustainability-dark.jpg",
  "/static/images/bg-sustainability-light.jpg",
  "/static/images/module-foodprint.jpg",
  "/static/images/module-ecycle.jpg",
  "/static/images/module-wastefinder.jpg",
  "/static/images/hero-foodprint.jpg",
  "/static/images/hero-ecycle.jpg",
  "/static/images/hero-wastefinder.jpg",
  "/static/manifest.webmanifest",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  // Network-first for API calls, HTML pages, JS, and CSS so deploys update immediately
  if (
    url.pathname.startsWith("/api/") ||
    request.mode === "navigate" ||
    url.pathname.startsWith("/static/js/") ||
    url.pathname.startsWith("/static/css/")
  ) {
    event.respondWith(
      fetch(request)
        .then((resp) => {
          if (resp.ok && url.origin === self.location.origin && !url.pathname.startsWith("/api/")) {
            const clone = resp.clone();
            caches.open(CACHE_NAME).then((c) => c.put(request, clone));
          }
          return resp;
        })
        .catch(() => caches.match(request).then((r) => r || caches.match("/")))
    );
    return;
  }

  // Stale-while-revalidate for static assets
  if (url.origin === self.location.origin) {
    event.respondWith(
      caches.match(request).then((cached) => {
        const fetched = fetch(request).then((resp) => {
          if (resp.ok) {
            const clone = resp.clone();
            caches.open(CACHE_NAME).then((c) => c.put(request, clone));
          }
          return resp;
        }).catch(() => cached);
        return cached || fetched;
      })
    );
  }
});
