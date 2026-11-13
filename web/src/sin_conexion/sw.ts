/// <reference lib="webworker" />
// Service worker (E12 §7, estrategia injectManifest de vite-plugin-pwa).
// Solo se cachean la aplicación, las entradas y la cartelera. Compras, pagos, apartados, fila y
// eventos van siempre a la red y nunca se reintentan en segundo plano: un pago repetido por el
// service worker sería un cobro doble.
import { ExpirationPlugin } from 'workbox-expiration'
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from 'workbox-precaching'
import { NavigationRoute, registerRoute } from 'workbox-routing'
import { NetworkFirst, StaleWhileRevalidate } from 'workbox-strategies'

import { CACHE_CARTELERA, CACHE_ENTRADAS, esRutaDeCartelera, esRutaDeEntradas } from './caches'

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: (string | { url: string; revision: string | null })[] }

precacheAndRoute(self.__WB_MANIFEST)
cleanupOutdatedCaches()

// Toda navegación abre la aplicación precargada, también sin red.
registerRoute(
  new NavigationRoute(createHandlerBoundToURL('/index.html'), { denylist: [/^\/api\//, /^\/simulador\//] }),
)

const mismoOrigenGet = (url: URL, request: Request) =>
  request.method === 'GET' && url.origin === self.location.origin

registerRoute(
  ({ url, request }) => mismoOrigenGet(url, request) && esRutaDeEntradas(url.pathname),
  new NetworkFirst({ cacheName: CACHE_ENTRADAS, networkTimeoutSeconds: 3 }),
)

registerRoute(
  ({ url, request }) => mismoOrigenGet(url, request) && esRutaDeCartelera(url.pathname),
  new StaleWhileRevalidate({
    cacheName: CACHE_CARTELERA,
    plugins: [new ExpirationPlugin({ maxEntries: 200, maxAgeSeconds: 24 * 3600 })],
  }),
)

// La versión nueva espera hasta que la persona pulse "Actualizar": nunca se recarga sola.
self.addEventListener('message', (evento) => {
  if ((evento.data as { type?: string } | null)?.type === 'SKIP_WAITING') void self.skipWaiting()
})
