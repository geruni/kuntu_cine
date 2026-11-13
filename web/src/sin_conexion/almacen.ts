// Datos guardados en el dispositivo. Al cerrar sesión o borrar la cuenta se eliminan (E12 §7).
import { CACHES_DE_DATOS } from './caches'

export async function borrarDatosLocales(): Promise<void> {
  if (typeof caches !== 'undefined') {
    await Promise.all(CACHES_DE_DATOS.map((nombre) => caches.delete(nombre).catch(() => false)))
  }
  if (typeof indexedDB !== 'undefined' && 'databases' in indexedDB) {
    const bases = await indexedDB.databases().catch(() => [])
    for (const b of bases) if (b.name) indexedDB.deleteDatabase(b.name)
  }
  try {
    sessionStorage.clear()
  } catch {
    // Almacenamiento bloqueado: no hay nada que borrar.
  }
}
