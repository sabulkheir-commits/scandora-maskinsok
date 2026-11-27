/* Scandora Maskinsök – service worker: appen startar även utan nät och visar senast hämtade annonser. */
const CACHE = "maskinsok-v2";
const SKAL = ["./", "index.html", "moln.js", "logo.png", "manifest.webmanifest", "ikon-180.png"];

self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SKAL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(k => Promise.all(k.filter(n => n !== CACHE).map(n => caches.delete(n)))).then(() => self.clients.claim())));

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  // Nätet först (alltid senaste versionen), cachen som reserv när nätet saknas
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const kopia = r.clone(); const nyckel = url.pathname.includes("/data/") ? url.origin + url.pathname : e.request;
      caches.open(CACHE).then(c => c.put(nyckel, kopia)); }
    return r;
  }).catch(() => caches.match(url.pathname.includes("/data/") ? url.origin + url.pathname : e.request)));
});
