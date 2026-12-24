'use strict';
// Online, the network always wins, so new versions arrive by themselves
// (within GitHub Pages' 10-minute cache time).
// Offline, or if the server takes too long, the saved copy is used.
const CACHE = 'pramsan-v1';
const FILES = ['./', 'app.js', 'style.css', 'data.json', 'mestieri.json', 'favicon.svg', 'manifest.webmanifest', 'icon-180.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png'];
const WAIT = 2500;
const URLS = new Set(FILES.map(f => new URL(f, self.registration.scope).href));

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES.map(f => new Request(f, { cache: 'no-cache' })))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  // other projects share this origin: only touch our own caches
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('pramsan-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const { request } = e, url = new URL(request.url);
  url.search = url.hash = '';
  if (url.href.endsWith('/index.html')) url.href = new URL('./', url).href;
  if (request.method !== 'GET' || !URLS.has(url.href)) return;
  const key = url.href;
  const network = fetch(key, { cache: 'no-cache' }).then(async r => {
    if (r.ok) { const copy = r.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(key, copy)).catch(() => {})); }
    return r;
  });
  const saved = () => caches.open(CACHE).then(c => c.match(key));
  e.respondWith((async () => {
    const late = new Promise(ok => setTimeout(ok, WAIT));
    const r = await Promise.race([network.catch(() => null), late]);
    return (r?.ok && r) || await saved() || r || network;
  })());
  e.waitUntil(network.catch(() => {}));
});
