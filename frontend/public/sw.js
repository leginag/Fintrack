/* Fintrack service worker: cache-first for static assets, network-first for API
   GETs so the app opens offline with last-known data ("as of" badges show age). */
// Bump the static cache version whenever index.html changes — documents are
// served cache-first, so an unchanged sw.js would pin the old shell forever.
const STATIC_CACHE = 'fintrack-static-v2';
const API_CACHE = 'fintrack-api-v1';

self.addEventListener('install', (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(STATIC_CACHE).then((c) => c.addAll(['./'])));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => ![STATIC_CACHE, API_CACHE].includes(k))
            .map((k) => caches.delete(k))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== location.origin) return;

  if (url.pathname.includes('/api/')) {
    // Never cache auth endpoints.
    if (url.pathname.includes('/api/auth/')) return;
    event.respondWith(
      fetch(request)
        .then((resp) => {
          if (resp.ok) {
            const clone = resp.clone();
            caches.open(API_CACHE).then((c) => c.put(request, clone));
          }
          return resp;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  event.respondWith(
    caches.match(request).then(
      (cached) =>
        cached ||
        fetch(request).then((resp) => {
          if (resp.ok && (url.pathname.includes('/assets/') || request.destination === 'document')) {
            const clone = resp.clone();
            caches.open(STATIC_CACHE).then((c) => c.put(request, clone));
          }
          return resp;
        })
    )
  );
});
