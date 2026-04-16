const CACHE_NAME = 'agrosmart-v1';
const urlsToCache = [
  '/',
  '/dashboard',
  '/schemes',
  '/crop',
  '/soil',
  '/price',
  '/irrigation',
  '/static/manifest.json'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => {
        return cache.addAll(urlsToCache);
      })
  );
});

self.addEventListener('fetch', event => {
  // Do not intercept non-GET requests (like POST for login)
  if (event.request.method !== 'GET') return;

  event.respondWith(
    fetch(event.request)
      .then(response => {
        // Optionally clone and cache the response here, though we'll keep it simple for now
        return response;
      })
      .catch(() => {
        // On network failure, try the cache
        return caches.match(event.request);
      })
  );
});
