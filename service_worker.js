// AgroSmart Service Worker — Offline-First PWA
const CACHE_NAME = 'agrosmart-v3';
const OFFLINE_URLS = [
    '/',
    '/crop',
    '/price',
    '/irrigation',
    '/calendar',
    '/fertilizer',
    '/schemes',
    '/diary',
    '/dashboard',
    '/static/css/style.css',
    '/static/js/app.js',
    '/manifest.json'
];

self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME).then(cache => cache.addAll(OFFLINE_URLS))
    );
    self.skipWaiting();
});

self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(keys =>
            Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
        )
    );
    self.clients.claim();
});

self.addEventListener('fetch', event => {
    if (event.request.method !== 'GET') return;
    event.respondWith(
        fetch(event.request)
            .then(response => {
                const clone = response.clone();
                caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
                return response;
            })
            .catch(() => caches.match(event.request).then(r => r || caches.match('/')))
    );
});

// Push notifications
self.addEventListener('push', event => {
    const data = event.data ? event.data.json() : {};
    event.waitUntil(
        self.registration.showNotification(data.title || 'AgroSmart', {
            body: data.body || 'New alert from AgroSmart',
            icon: '/static/img/icon-192.png',
            badge: '/static/img/icon-192.png',
            tag: 'agrosmart-alert'
        })
    );
});
