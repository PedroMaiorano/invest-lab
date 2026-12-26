/* Guarda o que não muda (nome com código) e busca o resto na rede, com cópia para abrir sem internet. */
const C = "invest-lab-2";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil((async () => { for (const k of await caches.keys()) if (k !== C && k.startsWith("invest-lab-")) await caches.delete(k); await self.clients.claim(); })()));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== location.origin) return;
  const fixo = /-[0-9a-f]{12}\./.test(u.pathname);
  e.respondWith((async () => {
    const c = await caches.open(C), guardado = await c.match(e.request); if (fixo && guardado) return guardado;
    try {
      const r = await fetch(e.request, fixo ? {} : { cache: "no-cache" }); if (r.ok) {
        await c.put(e.request, r.clone());
        if (fixo) { const base = u.pathname.replace(/-[0-9a-f]{12}\..*/, "-"); for (const k of await c.keys()) { const p = new URL(k.url).pathname; if (p !== u.pathname && p.startsWith(base)) await c.delete(k); } }
      } return r;
    } catch (x) { if (guardado) return guardado; throw x; }
  })());
});
