/* Caché del visor (plantilla: vite.config.js rellena versión y ficheros). De la biblioteca solo se guarda
   lo que se descarga, que va cifrado. Así las portadas no se vuelven a bajar y la web abre sin red. */
const SHELL = "shell-__VERSION__";
const LIBRARY = "library";
const PRECACHE = __PRECACHE__;
// Ficheros estáticos propios: un "Vary" del servidor no debe impedir encontrarlos sin red.
const MATCH = { ignoreVary: true };

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(SHELL)
      .then((c) => c.addAll(PRECACHE))
      // La primera visita pide vault.json antes de que la caché esté activa.
      .then(() => caches.open(LIBRARY).then((c) => c.add("library/vault.json")).catch(() => {}))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("shell-") && k !== SHELL).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function cacheFirst(request, name) {
  const cache = await caches.open(name);
  const hit = await cache.match(request, MATCH);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) await cache.put(request, res.clone());
  return res;
}

async function networkFirst(request, name, fallback = request) {
  const cache = await caches.open(name);
  try {
    const res = await fetch(request);
    if (res.ok) await cache.put(fallback, res.clone());
    return res;
  } catch (e) {
    const hit = await cache.match(fallback, MATCH);
    if (hit) return hit;
    throw e;
  }
}

self.addEventListener("fetch", (e) => {
  const { request } = e;
  const url = new URL(request.url);
  if (request.method !== "GET" || !url.href.startsWith(self.registration.scope)) return;
  const path = url.href.slice(self.registration.scope.length);
  if (path.startsWith("library/")) {
    // Las portadas se piden con cache "default" (nombre según contenido); vault e índices, "no-cache".
    e.respondWith(request.cache === "no-cache" ? networkFirst(request, LIBRARY) : cacheFirst(request, LIBRARY));
  } else if (request.mode === "navigate") {
    e.respondWith(networkFirst(request, SHELL, "./"));
  } else {
    e.respondWith(cacheFirst(request, SHELL));
  }
});
