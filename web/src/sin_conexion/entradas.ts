// Entradas guardadas en el dispositivo (E12 §7, RF-CLI-12): la aplicación las guarda en IndexedDB
// al recibirlas, con su `token_qr`, para mostrarlas y dibujar el QR sin conexión. Se borran al
// cerrar sesión (almacen.ts borra todas las bases).
import type { Entrada } from '../api/tipos'

export const BASE_DATOS = 'kc-datos'
const ENTRADAS = 'entradas'
const META = 'meta'
const CLAVE_ACTUALIZADO = 'entradas_actualizadas_en'

export interface EntradasGuardadas {
  entradas: Entrada[]
  /** Instante ISO de la última lista completa recibida del servidor, o null. */
  actualizadoEn: string | null
}

function abrir(): Promise<IDBDatabase> {
  return new Promise((resolver, rechazar) => {
    if (typeof indexedDB === 'undefined') return rechazar(new Error('sin_indexeddb'))
    const pedido = indexedDB.open(BASE_DATOS, 1)
    pedido.onupgradeneeded = () => {
      const bd = pedido.result
      if (!bd.objectStoreNames.contains(ENTRADAS)) bd.createObjectStore(ENTRADAS, { keyPath: 'id' })
      if (!bd.objectStoreNames.contains(META)) bd.createObjectStore(META)
    }
    pedido.onsuccess = () => resolver(pedido.result)
    pedido.onerror = () => rechazar(pedido.error ?? new Error('indexeddb'))
  })
}

function terminar(tx: IDBTransaction): Promise<void> {
  return new Promise((resolver, rechazar) => {
    tx.oncomplete = () => resolver()
    tx.onerror = () => rechazar(tx.error ?? new Error('indexeddb'))
    tx.onabort = () => rechazar(tx.error ?? new Error('indexeddb'))
  })
}

async function conBase<T>(fn: (bd: IDBDatabase) => Promise<T>): Promise<T> {
  const bd = await abrir()
  try {
    return await fn(bd)
  } finally {
    bd.close()
  }
}

/** Reemplaza todas las guardadas por la lista completa de `GET /yo/entradas`. */
export async function guardarEntradas(entradas: Entrada[], actualizadoEn: string): Promise<void> {
  await conBase(async (bd) => {
    const tx = bd.transaction([ENTRADAS, META], 'readwrite')
    const almacen = tx.objectStore(ENTRADAS)
    almacen.clear()
    for (const e of entradas) almacen.put(e)
    tx.objectStore(META).put(actualizadoEn, CLAVE_ACTUALIZADO)
    await terminar(tx)
  })
}

/** Agrega o actualiza algunas (p. ej. las de una compra recién completada). */
export async function agregarEntradas(entradas: Entrada[]): Promise<void> {
  if (entradas.length === 0) return
  await conBase(async (bd) => {
    const tx = bd.transaction(ENTRADAS, 'readwrite')
    for (const e of entradas) tx.objectStore(ENTRADAS).put(e)
    await terminar(tx)
  })
}

function leer<T>(pedido: IDBRequest<T>): Promise<T> {
  return new Promise((resolver, rechazar) => {
    pedido.onsuccess = () => resolver(pedido.result)
    pedido.onerror = () => rechazar(pedido.error ?? new Error('indexeddb'))
  })
}

export async function leerEntradas(): Promise<EntradasGuardadas> {
  try {
    return await conBase(async (bd) => {
      const tx = bd.transaction([ENTRADAS, META], 'readonly')
      const [entradas, actualizado] = await Promise.all([
        leer(tx.objectStore(ENTRADAS).getAll() as IDBRequest<Entrada[]>),
        leer(tx.objectStore(META).get(CLAVE_ACTUALIZADO) as IDBRequest<string | undefined>),
      ])
      return { entradas, actualizadoEn: actualizado ?? null }
    })
  } catch {
    // Sin IndexedDB (modo privado estricto): no hay nada guardado.
    return { entradas: [], actualizadoEn: null }
  }
}
