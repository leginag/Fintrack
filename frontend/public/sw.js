/* Fintrack service worker: cache-first for static assets, network-first for the
   page itself (so new releases show up) and for API GETs, so the app still opens
   offline with last-known data ("as of" badges show age). */
const STATIC_CACHE = 'fintrack-static-v2';
const API_CACHE = 'fintrack-api-v1';

self.addEventListener('install', (event) => {
  self.skipWaiting();
  event.waitUntil(
    // Bypass the HTTP cache, which may still hold the previous release's page.
    caches.open(STATIC_CACHE).then((c) => c.addAll([new Request('./', { cache: 'reload' })]))
  );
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

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request, { cache: 'no-cache' })
        .then((resp) => {
          if (resp.ok) {
            const clone = resp.clone();
            caches.open(STATIC_CACHE).then((c) => c.put(request, clone));
          }
          return resp;
        })
        .catch(() => caches.match(request).then((cached) => cached || caches.match('./')))
    );
    return;
  }

  event.respondWith(
    caches.match(request).then(
      (cached) =>
        cached ||
        fetch(request).then((resp) => {
          if (resp.ok && url.pathname.includes('/assets/')) {
            const clone = resp.clone();
            caches.open(STATIC_CACHE).then((c) => c.put(request, clone));
          }
          return resp;
        })
    )
  );
});
