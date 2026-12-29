const CACHE_NAME = 'family-timetable-v1';
const ASSETS = ['./', './index.html', './manifest.json', './icon-192.png', './icon-512.png'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(keys.map(k => k !== CACHE_NAME && caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  // 클라우드 동기화(Apps Script) 요청은 항상 네트워크로 바로 보낸다
  if (event.request.url.includes('script.google.com')) {
    return;
  }
  // 네트워크 우선(항상 최신 버전), 오프라인이면 캐시로
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
