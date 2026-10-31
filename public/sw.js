const CACHE_NAME = 'study-cache-v1';
const SHELL_ASSETS = [
  '/study/',
  '/study/manifest.webmanifest',
  '/study/favicon.svg',
  '/study/icons/icon-192.png',
  '/study/icons/icon-512.png',
  '/study/icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(SHELL_ASSETS);
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            return caches.delete(key);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;

  // Only handle GET requests
  if (request.method !== 'GET') return;

  const url = new URL(request.url);

  // Ignore cross-origin or non-http requests
  if (!url.protocol.startsWith('http') || url.origin !== self.location.origin) return;

  // Never intercept API calls - let page network stack and sessionWork handle API & retry logic
  if (url.pathname.startsWith('/study/api/')) return;

  // Handle SPA navigation requests (Network-first with offline App Shell fallback)
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => {
        return caches.match('/study/');
      })
    );
    return;
  }

  // Handle static assets (JS, CSS, Fonts, Images, KaTeX assets):
  // Cache-first strategy with background cache population
  const isStaticAsset =
    url.pathname.startsWith('/study/assets/') ||
    url.pathname.startsWith('/study/icons/') ||
    /\.(js|css|woff2|woff|ttf|png|jpg|jpeg|svg|ico)$/i.test(url.pathname);

  if (isStaticAsset) {
    event.respondWith(
      caches.match(request).then((cachedResponse) => {
        if (cachedResponse) {
          return cachedResponse;
        }
        return fetch(request).then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200) {
            const responseClone = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(request, responseClone);
            });
          }
          return networkResponse;
        }).catch(() => {
          return new Response('', { status: 408, statusText: 'Offline Asset Unavailable' });
        });
      })
    );
    return;
  }
});
