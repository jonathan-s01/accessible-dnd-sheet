// Lets the app open without a connection. Sheets themselves are kept by the page.
self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil(caches.open('app').then(c => c.add('/'))); });
self.addEventListener('activate', e => e.waitUntil(clients.claim()));
self.addEventListener('fetch', e => {
  if (new URL(e.request.url).pathname.startsWith('/lib/')) { // rules text: use the kept copy at once, refresh it for next time
    e.respondWith(caches.open('lib').then(async c => {
      const have = await c.match(e.request), fresh = fetch(e.request).then(r => { if (r.ok) c.put(e.request, r.clone()); return r; });
      if (!have) return fresh;
      e.waitUntil(fresh.catch(() => {})); return have;
    }));
    return;
  }
  if (e.request.mode !== 'navigate' || new URL(e.request.url).pathname !== '/') return; // only the app itself is kept
  e.respondWith((async () => {
    const cache = await caches.open('app');
    try {
      const r = await fetch(e.request, {signal: AbortSignal.timeout(4000)});
      if (r.ok) { await cache.put('/', r.clone()); return r; }
      return r.status >= 500 ? (await cache.match('/')) || r : r;
    } catch (err) { return (await cache.match('/')) || Response.error(); }
  })());
});
