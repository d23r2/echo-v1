// Public app shell only. Private API/media/auth responses are never cached.
const CACHE_NAME = "echo-shell-v2";
const ownCache = (name) => name.startsWith("echo-shell-");
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => ownCache(key) && key !== CACHE_NAME).map((key) => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin || url.search
      || request.headers.has("Authorization") || request.headers.has("X-Echo-Client")) return;
  if (url.pathname === "/api" || url.pathname.startsWith("/api/")) return;
  const shell = ["/", "/index.html", "/manifest.webmanifest"].includes(url.pathname);
  const asset = /^\/assets\/[^/]+-[A-Za-z0-9_-]{6,}\.(js|css)$/.test(url.pathname);
  const icon = /^\/icons\/[^/]+\.(png|svg)$/.test(url.pathname);
  if (!shell && !asset && !icon) return;

  event.respondWith((async () => {
    let cache, cached;
    try {
      cache = await caches.open(CACHE_NAME);
      cached = await cache.match(request);
    } catch { /* Storage can be denied/full; network access must still work. */ }
    if (!shell && cached) return cached;
    try {
      const response = await fetch(request);
      const control = response.headers.get("Cache-Control") || "";
      const type = response.headers.get("Content-Type") || "";
      const publicType = shell ? (url.pathname === "/manifest.webmanifest"
        ? /^(application\/manifest\+json|application\/json)(;|$)/.test(type) : /^text\/html(;|$)/.test(type))
        : asset ? /javascript|text\/css/.test(type) : /image\/(png|svg\+xml)/.test(type);
      if (cache && response.ok && !response.redirected && !/no-store|private/i.test(control) && publicType) {
        try {
          await cache.put(request, response.clone());
          const keys = await cache.keys();
          await Promise.all(keys.slice(0, Math.max(0, keys.length - 64)).map((key) => cache.delete(key)));
        } catch { /* A valid network response wins over quota/pruning failure. */ }
      }
      return response;
    } catch {
      return cached || new Response("Offline. Reconnect to authenticated Echo.", { status: 503 });
    }
  })());
});
