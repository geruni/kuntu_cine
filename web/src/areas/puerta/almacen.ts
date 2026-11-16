// Estado local del lector en IndexedDB (E09 §10.2): manifiesto (por función), llaves, usadas,
// asientos_ingresados, pendientes y hlc, más el dispositivo registrado y la sesión del lector.
// Nada de esto lleva datos personales. Al cerrar sesión se borra (sin_conexion/almacen.ts), pero
// solo después de confirmar si quedan pendientes (Area.tsx).
import type { Dispositivo } from '../../api/tipos'
import { BASE_PUERTA } from '../../sin_conexion/almacen'
import type { Cambios, EstadoLocal, FuncionLocal, Hlc, Pendiente, Usada } from './decision'

const VERSION = 1
const ALMACENES = ['meta', 'manifiesto', 'llaves', 'usadas', 'asientos_ingresados', 'pendientes'] as const
type Almacen = (typeof ALMACENES)[number]

/** Lo que el lector eligió al empezar. */
export interface SesionLector {
  activas: string[]
  sedeCodigo: string | null
  abreMinAntes: number
  cierraMinDespues: number
  /** `manifiesto.generado_en` más reciente: el "último ms visto del servidor" del hlc. */
  servidorMs: number
}

export interface Guardado {
  dispositivo: Dispositivo | null
  sesion: SesionLector | null
  hlc: Hlc | null
  estado: EstadoLocal
  llaves: { kid: string; clave_publica: string }[]
  pendientes: Pendiente[]
}

let conexion: Promise<IDBDatabase> | null = null

const comoPromesa = <T>(pedido: IDBRequest<T>) =>
  new Promise<T>((ok, mal) => {
    pedido.onsuccess = () => ok(pedido.result)
    pedido.onerror = () => mal(pedido.error)
  })

function abrir(): Promise<IDBDatabase> {
  if (conexion) return conexion
  conexion = new Promise<IDBDatabase>((ok, mal) => {
    if (typeof indexedDB === 'undefined') {
      mal(new Error('sin IndexedDB'))
      return
    }
    const pedido = indexedDB.open(BASE_PUERTA, VERSION)
    pedido.onupgradeneeded = () => {
      const bd = pedido.result
      for (const nombre of ALMACENES) {
        if (!bd.objectStoreNames.contains(nombre)) bd.createObjectStore(nombre)
      }
    }
    pedido.onsuccess = () => {
      const bd = pedido.result
      // Al cerrar sesión se borra la base: esta conexión se suelta para no bloquearlo.
      bd.onversionchange = () => {
        bd.close()
        conexion = null
      }
      ok(bd)
    }
    pedido.onerror = () => mal(pedido.error)
    pedido.onblocked = () => mal(new Error('base bloqueada'))
  })
  conexion.catch(() => {
    conexion = null
  })
  return conexion
}

/** Una transacción sobre varios almacenes; se resuelve al confirmarse (`complete`). */
async function escribir(almacenes: readonly Almacen[], hacer: (tx: IDBTransaction) => void): Promise<void> {
  const bd = await abrir()
  await new Promise<void>((ok, mal) => {
    const tx = bd.transaction(almacenes as Almacen[], 'readwrite')
    tx.oncomplete = () => ok()
    tx.onerror = () => mal(tx.error)
    tx.onabort = () => mal(tx.error ?? new Error('transacción abortada'))
    hacer(tx)
  })
}

async function todo<T>(bd: IDBDatabase, almacen: Almacen): Promise<[string, T][]> {
  const tx = bd.transaction(almacen, 'readonly')
  const os = tx.objectStore(almacen)
  const [claves, valores] = await Promise.all([comoPromesa(os.getAllKeys()), comoPromesa(os.getAll())])
  return claves.map((k, i) => [String(k), valores[i] as T])
}

export async function leer(): Promise<Guardado> {
  const bd = await abrir()
  const [meta, manifiesto, llaves, usadas, asientos, pendientes] = await Promise.all([
    todo<unknown>(bd, 'meta'),
    todo<FuncionLocal>(bd, 'manifiesto'),
    todo<{ kid: string; clave_publica: string }>(bd, 'llaves'),
    todo<Usada>(bd, 'usadas'),
    todo<string>(bd, 'asientos_ingresados'),
    todo<Pendiente>(bd, 'pendientes'),
  ])
  const m = Object.fromEntries(meta) as { dispositivo?: Dispositivo; sesion?: SesionLector; hlc?: Hlc }
  const sesion = m.sesion ?? null
  return {
    dispositivo: m.dispositivo ?? null,
    sesion,
    hlc: m.hlc ?? null,
    estado: {
      sedeCodigo: sesion?.sedeCodigo ?? null,
      activas: sesion?.activas ?? [],
      abreMinAntes: sesion?.abreMinAntes ?? 0,
      cierraMinDespues: sesion?.cierraMinDespues ?? 0,
      manifiesto: Object.fromEntries(manifiesto),
      usadas: Object.fromEntries(usadas),
      asientos: Object.fromEntries(asientos),
    },
    llaves: llaves.map(([, v]) => v),
    pendientes: pendientes.map(([, v]) => v),
  }
}

export async function guardarDispositivo(d: Dispositivo): Promise<void> {
  await escribir(['meta'], (tx) => tx.objectStore('meta').put(d, 'dispositivo'))
}

export async function leerDispositivo(): Promise<Dispositivo | null> {
  const bd = await abrir()
  return ((await comoPromesa(bd.transaction('meta').objectStore('meta').get('dispositivo'))) as Dispositivo | undefined) ?? null
}

export async function contarPendientes(): Promise<number> {
  try {
    const bd = await abrir()
    return await comoPromesa(bd.transaction('pendientes').objectStore('pendientes').count())
  } catch {
    return 0
  }
}

/** Reemplaza el manifiesto y las llaves (cada descarga trae todo lo de sus funciones). */
export async function guardarManifiesto(
  sesion: SesionLector,
  funciones: readonly FuncionLocal[],
  llaves: readonly { kid: string; clave_publica: string }[],
): Promise<void> {
  await escribir(['meta', 'manifiesto', 'llaves'], (tx) => {
    tx.objectStore('meta').put(sesion, 'sesion')
    const m = tx.objectStore('manifiesto')
    m.clear()
    for (const f of funciones) m.put(f, f.id)
    const l = tx.objectStore('llaves')
    l.clear()
    for (const k of llaves) l.put(k, k.kid)
  })
}

/** Deja de leer: se olvidan las funciones elegidas (los pendientes y lo usado se quedan). */
export async function olvidarFunciones(): Promise<void> {
  await escribir(['meta'], (tx) => tx.objectStore('meta').delete('sesion'))
}

/** Lo que deja una decisión, todo en una transacción: si el navegador se cierra, no queda a medias. */
export async function registrarDecision(cambios: Cambios | null, pendiente: Pendiente | null, hlc: Hlc | null): Promise<void> {
  await escribir(['meta', 'usadas', 'asientos_ingresados', 'pendientes'], (tx) => {
    if (cambios) {
      tx.objectStore('usadas').put(cambios.usada[1], cambios.usada[0])
      if (cambios.asiento) tx.objectStore('asientos_ingresados').put(cambios.asiento[1], cambios.asiento[0])
    }
    if (pendiente) tx.objectStore('pendientes').put(pendiente, pendiente.id)
    if (hlc) tx.objectStore('meta').put(hlc, 'hlc')
  })
}

/** Borra solo lo que el servidor confirmó. */
export async function borrarPendientes(ids: readonly string[]): Promise<void> {
  if (ids.length === 0) return
  await escribir(['pendientes'], (tx) => {
    const p = tx.objectStore('pendientes')
    for (const id of ids) p.delete(id)
  })
}
