// Datos guardados en el dispositivo. Al cerrar sesión o borrar la cuenta se eliminan (E12 §7).
import { CACHES_DE_DATOS } from './caches'
import { BASE_DATOS } from './entradas'

export async function borrarDatosLocales(): Promise<void> {
  if (typeof caches !== 'undefined') {
    await Promise.all(CACHES_DE_DATOS.map((nombre) => caches.delete(nombre).catch(() => false)))
  }
  if (typeof indexedDB !== 'undefined') {
    // `databases()` no existe en todos los navegadores: la base de las entradas se borra por nombre.
    const bases = 'databases' in indexedDB ? await indexedDB.databases().catch(() => []) : []
    for (const nombre of new Set([BASE_DATOS, ...bases.map((b) => b.name)])) if (nombre) indexedDB.deleteDatabase(nombre)
  }
  try {
    sessionStorage.clear()
  } catch {
    // Almacenamiento bloqueado: no hay nada que borrar.
  }
}
