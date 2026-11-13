// Nombres de las cachés de datos del service worker (E12 §7). Las comparte la aplicación para
// borrarlas al cerrar sesión.
export const CACHE_ENTRADAS = 'kc-entradas'
export const CACHE_CARTELERA = 'kc-cartelera'
export const CACHES_DE_DATOS = [CACHE_ENTRADAS, CACHE_CARTELERA]

/** Entradas: network first con respaldo en caché (E12 §7). */
export function esRutaDeEntradas(ruta: string): boolean {
  return ruta === '/api/v1/yo/entradas' || /^\/api\/v1\/entradas\/[^/]+$/.test(ruta)
}

/** Cartelera y fichas: stale while revalidate (E12 §7). */
export function esRutaDeCartelera(ruta: string): boolean {
  return /^\/api\/v1\/(cartelera|sedes|peliculas)(\/[^/]+)?$/.test(ruta)
}
