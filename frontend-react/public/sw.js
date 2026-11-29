const CACHE = "scam-detector-shell-v2";
const SHELL = ["/", "/static/site.webmanifest", "/static/scam-detector-icon.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((key) => key.startsWith("scam-detector-shell-") && key !== CACHE).map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  const cacheable = request.mode === "navigate" || ["script", "style", "image", "font"].includes(request.destination);
  if (!cacheable) return;
  event.respondWith(fetch(request).then((response) => {
    if (response.ok) caches.open(CACHE).then((cache) => cache.put(request, response.clone()));
    return response;
  }).catch(() => caches.match(request).then(async (cached) => cached || (request.mode === "navigate" ? await caches.match("/") : null) || Response.error())));
});
